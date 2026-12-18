---
level: Intermediate
summary: Building production images for Java services, multi-stage Dockerfiles, Spring Boot layered jars with a runnable model of the build cache showing 1615 MB versus 238 MB pushed over 19 commits, base image choices, non-root users, small and patched images, and alternatives such as Buildpacks and Jib.
objectives:
  - Write a multi-stage Dockerfile for a Spring Boot service
  - Order layers so the build cache works
  - Choose a base image and keep images small, non-root and patched
related: [kubernetes/01-containers-from-first-principles.md, kubernetes/03-the-jvm-in-a-container.md, spring-boot/index.md]
refs: [docker-practices, docker-cache, docker-multistage, boot-dockerfiles]
---
# Building Java images

## The build cache decides your build and push time

Docker caches each instruction's result. A step is reused only if **it and every step before it** are unchanged. So put what changes rarely first (base image, dependencies) and what changes on every commit last (your classes).

A Spring Boot fat jar holds dependencies and code together, so copying it as one file creates one 85 MB layer that changes on every commit. Boot can split the jar into layers instead:

```java title="LayerCache.java"
import java.util.*;

/** Docker layer caching: a step is reused only if it and every step before it are unchanged. Order the Dockerfile by change rate. */
public class LayerCache {
    record Step(String instruction, String inputs, int sizeMb) {}

    /** Returns MB rebuilt and pushed when going from 'before' to 'after' inputs. */
    static int rebuilt(List<Step> steps, Map<String, String> before, Map<String, String> after) {
        int mb = 0; boolean cacheValid = true;
        for (Step s : steps) {
            boolean changed = !Objects.equals(before.get(s.inputs()), after.get(s.inputs()));
            if (changed) cacheValid = false;                 // this layer and every later one are rebuilt
            if (!cacheValid) mb += s.sizeMb();
        }
        return mb;
    }

    public static void main(String[] args) {
        List<Step> naive = List.of(
            new Step("FROM eclipse-temurin:25-jre", "base", 0),
            new Step("COPY app.jar /app/app.jar", "fatjar", 85));          // dependencies and code in one layer
        List<Step> layered = List.of(
            new Step("FROM eclipse-temurin:25-jre", "base", 0),
            new Step("COPY dependencies/ ./", "deps", 78),                 // changes when the build file changes
            new Step("COPY spring-boot-loader/ ./", "loader", 1),
            new Step("COPY snapshot-dependencies/ ./", "snapshots", 2),
            new Step("COPY application/ ./", "code", 4));                  // changes on every commit

        Map<String, String> v1 = Map.of("base", "jre25.0.1", "deps", "lock-a", "loader", "4.2.1", "snapshots", "s1", "code", "c1",
                                        "fatjar", "lock-a+c1");
        List<Map<String, String>> commits = new ArrayList<>();
        for (int i = 2; i <= 20; i++) {
            Map<String, String> next = new HashMap<>(i == 2 ? v1 : commits.get(commits.size() - 1));
            next.put("code", "c" + i);
            if (i % 10 == 0) next.put("deps", "lock-" + i);               // a dependency bump every 10 commits
            next.put("fatjar", next.get("deps") + "+" + next.get("code"));
            commits.add(next);
        }
        int naiveMb = 0, layeredMb = 0; Map<String, String> prev = v1;
        for (Map<String, String> c : commits) { naiveMb += rebuilt(naive, prev, c); layeredMb += rebuilt(layered, prev, c); prev = c; }
        System.out.println("19 commits, 1 dependency change:");
        System.out.println("  fat jar in one layer:     " + naiveMb + " MB rebuilt and pushed");
        System.out.println("  Spring Boot layered jar:  " + layeredMb + " MB rebuilt and pushed");

        Map<String, String> baseBump = new HashMap<>(prev); baseBump.put("base", "jre25.0.2");
        System.out.println("  a base image patch rebuilds everything: " + rebuilt(layered, prev, baseBump) + " MB");
    }
}
```

```text title="Output"
19 commits, 1 dependency change:
  fat jar in one layer:     1615 MB rebuilt and pushed
  Spring Boot layered jar:  238 MB rebuilt and pushed
  a base image patch rebuilds everything: 85 MB
```

Layered, a normal commit rebuilds and pushes 4 MB instead of 85 MB, and every node pulling the new version downloads 4 MB. A base image patch still rebuilds everything, which is correct: you want security fixes in.

## A production Dockerfile

```dockerfile title="Dockerfile"
# syntax=docker/dockerfile:1
# Stage 1: build and split the Spring Boot jar into layers
FROM eclipse-temurin:25-jdk AS build
WORKDIR /src
COPY mvnw pom.xml ./
COPY .mvn .mvn
RUN --mount=type=cache,target=/root/.m2 ./mvnw -q dependency:go-offline      # cached until pom.xml changes
COPY src src
RUN --mount=type=cache,target=/root/.m2 ./mvnw -q package -DskipTests
RUN java -Djarmode=tools -jar target/orders.jar extract --layers --launcher --destination /layers

# Stage 2: runtime image, no JDK, no Maven, no source
FROM eclipse-temurin:25-jre
RUN groupadd --system app && useradd --system --gid app app
WORKDIR /app
COPY --from=build /layers/dependencies/ ./               # changes rarely
COPY --from=build /layers/spring-boot-loader/ ./
COPY --from=build /layers/snapshot-dependencies/ ./
COPY --from=build /layers/application/ ./                # changes on every commit
USER app
EXPOSE 8080
ENTRYPOINT ["java", "-XX:MaxRAMPercentage=70", "-XX:+ExitOnOutOfMemoryError", "org.springframework.boot.loader.launch.JarLauncher"]
```

- **Multi-stage**: the JDK, Maven and source stay in the build stage. The runtime image has only a JRE and the layers.
- `--mount=type=cache` keeps the Maven repository between builds without putting it in a layer.
- `-Djarmode=tools ... extract --layers --launcher` is the Spring Boot 3.3+ and 4.x form (the older `layertools` mode is deprecated).
- **Exec-form `ENTRYPOINT`** so the JVM is PID 1 and receives `SIGTERM`.
- **`USER app`**: never run as root. Kubernetes can enforce this with `runAsNonRoot: true` ([lesson 9](09-config-secrets-and-statefulsets.md)).
- Add a `.dockerignore` (`target/`, `.git/`, `*.log`, `.env`) so the build context is small and secrets do not leak into layers.

```mermaid
flowchart LR
    %% narration: Source and the Maven cache feed the build stage, which produces the layered jar. Only the extracted layers
    %% narration: are copied into a JRE-only runtime stage, which is pushed to the registry and pulled by nodes, layer by layer.
    SRC["source and pom.xml"] --> B["build stage: JDK + Maven"]
    CACHE["Maven cache mount"] --> B
    B --> L["extracted layers: dependencies, loader, snapshots, application"]
    L --> R["runtime stage: JRE + non-root user"]
    R --> REG["registry, by digest"]
    REG --> N["nodes pull only changed layers"]
```

## Choosing a base image

| Base | Size | Shell and package manager | Use when |
|---|---|---|---|
| `eclipse-temurin:25-jre` (Ubuntu) | Medium | Yes | Default: familiar, easy to debug |
| `-alpine` variants | Small | Yes (musl libc) | Size matters and your native libraries work with musl |
| Distroless Java | Small | No | Production hardening: less to patch and less to exploit; debug with `kubectl debug` ([lesson 11](11-debugging-and-operating.md)) |
| `jlink` custom runtime | Smallest | Your choice | You want only the JDK modules you use (`jdeps --print-module-deps` lists them) |

Whatever you pick: **rebuild regularly** so base image fixes reach production, scan images in CI, and pin the base by digest in high-assurance pipelines.

## Without a Dockerfile

- **Cloud Native Buildpacks** (`mvn spring-boot:build-image`) produce a layered, non-root image with a memory calculator that sizes the JVM from the container limit.
- **Jib** (Maven or Gradle plugin) builds layered images without a Docker daemon, which suits CI.

Both are good defaults for teams that do not want to own a Dockerfile; the Dockerfile route gives full control.

## Common pitfalls

- **`COPY . .` before dependency resolution.** Any file change invalidates the dependency layer, and every build downloads the internet.
- **Secrets in build args or layers.** Layers are forever, even if a later step deletes the file. Use build secrets (`--mount=type=secret`).
- **Shipping a JDK and build tools.** Larger image, larger attack surface.
- **Shell-form `ENTRYPOINT java -jar app.jar`.** `/bin/sh` becomes PID 1 and does not forward `SIGTERM`.

## Interview angle

??? question "How do you make Java image builds fast?"
    Order layers by change rate. Use a multi-stage build with dependencies resolved in their own cached step (or a cache mount), and split the Spring Boot jar into layers so a commit changes only the small application layer. Then builds reuse the cache and nodes pull only a few MB per release.

??? question "What makes a production container image good?"
    Small, with only a JRE and the app; non-root; exec-form entrypoint so signals reach the JVM; no secrets in layers; deployed by digest; rebuilt often to pick up base image patches; scanned in CI.
