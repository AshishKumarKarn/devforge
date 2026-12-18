---
level: Intermediate
summary: What a container really is, Linux namespaces for isolation and cgroups for limits, images as content-addressed layers with a runnable model showing why tags move and digests do not, containers versus virtual machines, and what happens when you run one.
objectives:
  - Explain a container as a process with namespaces and cgroups
  - Explain image layers, manifests, tags and digests
  - Choose between containers and virtual machines
related: [kubernetes/02-building-java-images.md, kubernetes/03-the-jvm-in-a-container.md, hld/00-foundations/20-operating-at-scale/index.md]
refs: [linux-namespaces, cgroup-v2, oci-image]
---
# Containers from first principles

A container is **an ordinary Linux process** that the kernel shows a restricted view of the machine and holds to resource limits. There is no "container" object in the kernel: there are two features, used together.

| Kernel feature | What it does | What you notice |
|---|---|---|
| **Namespaces** | Give the process its own view of PIDs, network, mount points, hostname, users, IPC | It is PID 1, has its own `eth0` and its own `/` |
| **cgroups (v2)** | Limit and account CPU, memory, I/O, PIDs | Exceed the memory limit and the kernel kills it (OOMKilled, exit code 137) |
| Union filesystem (overlayfs) | Stacks read-only image layers with one writable layer on top | Writes vanish when the container is removed |
| Capabilities, seccomp | Drop root powers and block syscalls | `root` inside is far weaker than root on the host |

Because a container shares the host kernel, it starts in milliseconds and costs almost nothing beyond its own process. A virtual machine boots its own kernel: stronger isolation, slower start, more memory.

| | Container | Virtual machine |
|---|---|---|
| Isolation boundary | Kernel features, shared kernel | Hypervisor, separate kernel |
| Start time | Milliseconds plus your app's start | Seconds to minutes |
| Density | Hundreds per node | Tens per host |
| Use when | Packaging and running your own services | Untrusted multi-tenant code, a different OS, hard isolation (or sandboxed runtimes such as gVisor and Kata) |

On a Mac or Windows laptop, Docker Desktop runs a small Linux VM, and your containers run inside it. That is why containers there use the VM's memory, not the laptop's.

## What `docker run` does

```mermaid
sequenceDiagram
    %% narration: The CLI asks the daemon to run an image. The daemon pulls only the layers it lacks, by digest,
    %% narration: then asks containerd and runc to create namespaces and a cgroup and start the process.
    %% narration: The process is then just a Linux process that the kernel isolates and limits.
    participant U as docker CLI
    participant D as dockerd
    participant R as registry
    participant C as containerd and runc
    participant K as Linux kernel
    U->>D: run orders:1.4
    D->>R: resolve tag orders:1.4 to a manifest digest
    R-->>D: manifest sha256:f714... listing layer digests
    D->>R: pull only the layers this host does not have
    D->>C: create container from the layers plus a writable layer
    C->>K: clone with new PID, network, mount, UTS, IPC namespaces
    C->>K: create cgroup with memory.max and cpu.max, add the process
    C->>K: exec java ... as PID 1 inside the namespaces
    Note over K: from here it is an ordinary process, isolated by namespaces and limited by cgroups
```

PID 1 matters: it receives `SIGTERM` when the container stops, and it must reap zombie children. Run `java` directly (exec form `ENTRYPOINT ["java", ...]`), not through `sh -c`, or the shell swallows the signal and the JVM gets killed after the grace period instead of shutting down cleanly.

## Images are content-addressed

An image is a **manifest** listing **layers**, each a tar of filesystem changes. Every layer is named by the SHA-256 of its content, and the image itself by the hash of its manifest. Two consequences: identical layers are stored and pulled once per node, and a digest can never point at different content.

```java title="ImageDigest.java"
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;

/** OCI images are content-addressed: a layer's name is the hash of its bytes, the image's name is the hash of its manifest. Tags are just movable labels. */
public class ImageDigest {
    static String sha256(String s) throws Exception {
        return "sha256:" + HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(s.getBytes(StandardCharsets.UTF_8))).substring(0, 16);
    }

    public static void main(String[] args) throws Exception {
        String jre = "jre 25.0.1 files", deps = "spring-boot 4.2.1 + 140 jars", codeV1 = "orders classes v1", codeV2 = "orders classes v2";
        List<String> v1 = List.of(sha256(jre), sha256(deps), sha256(codeV1));
        List<String> v2 = List.of(sha256(jre), sha256(deps), sha256(codeV2));
        String m1 = sha256(String.join(",", v1)), m2 = sha256(String.join(",", v2));
        System.out.println("v1 layers " + v1 + "\n   manifest " + m1);
        System.out.println("v2 layers " + v2 + "\n   manifest " + m2);
        System.out.println("layers shared, pulled once per node: " + v1.stream().filter(v2::contains).count() + " of 3");

        Map<String, String> tags = new HashMap<>();
        tags.put("orders:1.4", m1);
        String deployedByTag = tags.get("orders:1.4");
        tags.put("orders:1.4", m2);                                    // someone re-pushes the same tag
        System.out.println("orders:1.4 resolved at deploy " + deployedByTag + ", on a new node later " + tags.get("orders:1.4"));
        System.out.println("pinned orders@" + m1 + " resolves to " + m1 + " forever");
    }
}
```

```text title="Output"
v1 layers [sha256:9fe2c4f12fdd11c0, sha256:a667a6ba1e738f48, sha256:9d5531839e5fbbfe]
   manifest sha256:f7140ebd21551313
v2 layers [sha256:9fe2c4f12fdd11c0, sha256:a667a6ba1e738f48, sha256:016abfdee319f0df]
   manifest sha256:123ec8bbf9789e7c
layers shared, pulled once per node: 2 of 3
orders:1.4 resolved at deploy sha256:f7140ebd21551313, on a new node later sha256:123ec8bbf9789e7c
pinned orders@sha256:f7140ebd21551313 resolves to sha256:f7140ebd21551313 forever
```

- Version 2 changed only the code layer, so a node that already has version 1 pulls one small layer.
- **Tags are mutable**: `orders:1.4` can be re-pushed, and two nodes pulling the "same" tag an hour apart can run different code. In production, deploy by **digest** (`image: registry/orders:1.4@sha256:...`), which most CD tools resolve for you, and make release tags immutable in the registry.
- `latest` is not special, just a default tag name. Never deploy it.

## Common pitfalls

- **Writing data inside the container.** The writable layer disappears with the container. Use volumes, or better, external storage.
- **One container, many processes.** Run one main process per container. Supervisors inside containers hide crashes from the orchestrator.
- **Running as root.** Root inside a container is still uid 0 on the host kernel, so a breakout is worse. Use a non-root user ([next lesson](02-building-java-images.md)).
- **Assuming the container's limits are visible to `top` or `free`.** Those read `/proc` for the host. The cgroup files (`/sys/fs/cgroup/memory.max`, `cpu.max`) hold the real limits, and the JVM reads them ([lesson 3](03-the-jvm-in-a-container.md)).

## Interview angle

??? question "What is a container, really?"
    A process isolated with Linux namespaces (its own PID, network, mount, hostname and user view) and limited with cgroups (CPU, memory, I/O, PIDs), running from a layered, content-addressed filesystem image. It shares the host kernel, which makes it light and fast to start but a weaker isolation boundary than a VM.

??? question "Why deploy by digest instead of tag?"
    A tag is a movable label; a digest is the hash of the image manifest and can only ever mean that content. Deploying by digest makes rollouts reproducible and rollbacks exact, and stops a re-pushed tag from changing what new nodes run.
