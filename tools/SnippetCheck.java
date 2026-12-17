import com.sun.source.util.JavacTask;
import java.io.*;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.TimeUnit;
import java.util.regex.*;
import javax.tools.*;

/**
 * Validates every ```java block in docs/.
 *
 *   title="Name.java"   complete program: compiled with -Xlint off and, if the next fence is
 *                       ```text title="Output", executed and compared line by line.
 *   (no title)          fragment: must parse as a file, as class members, or as statements.
 *
 * A first line of "// preview" enables preview features. "// does not compile" inverts the check.
 * Run with: java tools/SnippetCheck.java [path-filter]
 */
public class SnippetCheck {
    static final Pattern BLOCK = Pattern.compile(
        "^([ ]*)```java(?!\\w)([^\\n]*)\\n(.*?)^\\1```[ ]*\\n(?:\\s*\\1```text title=\"Output\"[^\\n]*\\n(.*?)^\\1```)?",
        Pattern.MULTILINE | Pattern.DOTALL);
    static final JavaCompiler JAVAC = ToolProvider.getSystemJavaCompiler();
    static final String RELEASE = String.valueOf(Runtime.version().feature());

    record Source(String name, String code) {
        JavaFileObject file() {
            return new SimpleJavaFileObject(URI.create("string:///" + name), JavaFileObject.Kind.SOURCE) {
                @Override public CharSequence getCharContent(boolean b) { return code; }
            };
        }
    }

    public static void main(String[] args) throws Exception {
        String filter = args.length > 0 ? args[0] : "";
        int complete = 0, ran = 0, fragments = 0;
        List<String> errors = new ArrayList<>();
        List<Path> pages;
        try (var s = Files.walk(Path.of("docs"))) {
            pages = s.filter(p -> p.toString().endsWith(".md") && p.toString().contains(filter)).sorted().toList();
        }
        for (Path page : pages) {
            String text = Files.readString(page);
            Matcher m = BLOCK.matcher(text);
            while (m.find()) {
                String where = page + ":" + (text.substring(0, m.start()).lines().count() + 1);
                String code = dedent(m.group(3), m.group(1).length());
                Matcher title = Pattern.compile("title=\"([\\w.-]+\\.java)\"").matcher(m.group(2));
                boolean preview = code.startsWith("// preview"), broken = code.contains("// does not compile");
                if (title.find()) {
                    complete++;
                    Path out = Files.createTempDirectory("snippet");
                    List<String> opts = new ArrayList<>(List.of("-d", out.toString(), "-Xlint:none", "-proc:none"));
                    if (preview) opts.addAll(List.of("--enable-preview", "--release", RELEASE));
                    String diag = compile(new Source(title.group(1), code), opts);
                    if (broken == diag.isEmpty()) errors.add(where + " " + title.group(1) + (broken ? " unexpectedly compiles" : "\n" + diag));
                    if (m.group(4) != null && diag.isEmpty()) {
                        ran++;
                        String want = dedent(m.group(4), m.group(1).length()).stripTrailing();
                        String got = run(out, title.group(1).replace(".java", ""), preview);
                        if (!want.equals(got)) errors.add(where + " output mismatch\n--- documented\n" + want + "\n--- actual\n" + got);
                    }
                    try (var s = Files.walk(out)) { s.sorted(Comparator.reverseOrder()).forEach(p -> p.toFile().delete()); }
                } else {
                    fragments++;
                    if (broken) continue;
                    List<String> shapes = List.of(code, "class S {\n" + code + "\n}", "class S { void m() throws Exception {\n" + code + "\n} }");
                    String first = null;
                    boolean ok = false;
                    for (String shape : shapes) {
                        String d = parse(shape);
                        if (d.isEmpty()) { ok = true; break; }
                        first = d;
                    }
                    if (!ok) errors.add(where + " fragment does not parse\n" + first);
                }
            }
        }
        errors.forEach(e -> System.out.println("FAIL " + e + "\n"));
        System.out.printf("JDK %s: %d programs compiled, %d executed with matching output, %d fragments parsed, %d failures%n",
            RELEASE, complete, ran, fragments, errors.size());
        System.exit(errors.isEmpty() ? 0 : 1);
    }

    static String compile(Source src, List<String> opts) {
        var diags = new DiagnosticCollector<JavaFileObject>();
        boolean ok = JAVAC.getTask(null, null, diags, opts, null, List.of(src.file())).call();
        return ok ? "" : render(diags);
    }

    static String parse(String code) throws IOException {
        var diags = new DiagnosticCollector<JavaFileObject>();
        var task = (JavacTask) JAVAC.getTask(null, null, diags,
            List.of("--enable-preview", "--release", RELEASE), null, List.of(new Source("S.java", code).file()));
        task.parse();
        return render(diags);
    }

    static String render(DiagnosticCollector<JavaFileObject> diags) {
        var sb = new StringBuilder();
        for (var d : diags.getDiagnostics())
            if (d.getKind() == Diagnostic.Kind.ERROR) sb.append("  line ").append(d.getLineNumber()).append(": ").append(d.getMessage(null)).append('\n');
        return sb.toString();
    }

    static String run(Path cp, String main, boolean preview) throws Exception {
        List<String> cmd = new ArrayList<>(List.of(Path.of(System.getProperty("java.home"), "bin", "java").toString()));
        if (preview) cmd.add("--enable-preview");
        cmd.addAll(List.of("-cp", cp.toString(), main));
        Process p = new ProcessBuilder(cmd).redirectErrorStream(true).start();
        String out = new String(p.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
        if (!p.waitFor(60, TimeUnit.SECONDS)) { p.destroyForcibly(); return "<timeout>"; }
        return out.stripTrailing();
    }

    static String dedent(String s, int n) {
        var sb = new StringBuilder();
        s.lines().forEach(l -> sb.append(l.length() >= n ? l.substring(n) : l.stripLeading()).append('\n'));
        return sb.toString();
    }
}
