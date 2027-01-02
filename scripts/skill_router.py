"""Fast, prompt-led skill recommendations with bounded project context."""
from pathlib import Path
import json
import re
import sys
import time
import unicodedata
from itertools import islice
from skill_components import validate_skill_distribution_rights


# Root markers only: routing never walks source trees or reads project file bodies.
_STACK_MARKERS = (
    ("python", {"pyproject.toml", "requirements.txt", "requirements-dev.txt", "setup.py", "setup.cfg", "Pipfile"}),
    ("javascript", {"package.json", "package-lock.json", "pnpm-lock.yaml", "yarn.lock", "bun.lockb"}),
    ("rust", {"Cargo.toml"}),
    ("go", {"go.mod"}),
    ("java", {"pom.xml", "build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts"}),
    ("php", {"composer.json"}),
    ("ruby", {"Gemfile"}),
    ("dotnet", {"global.json", "Directory.Build.props"}),
)
_WEB_MARKERS = {"index.html", "vite.config.ts", "vite.config.js", "next.config.js", "next.config.ts",
                "nuxt.config.ts", "svelte.config.js", "astro.config.mjs"}
_SHALLOW_CODE_DIRS = ("scripts", "src", "app", "backend", "frontend", "tests")
_MAX_NESTED_ENTRIES = 512
_MAX_DISCOVERED_SKILLS = 256
_MAX_SKILL_METADATA_BYTES = 8192
_SKILL_NAME_RE = re.compile(r"^[a-z0-9]+(?:[-:][a-z0-9]+)*$")
_EXTENSION_STACK = {".py": "python", ".js": "javascript", ".jsx": "javascript", ".ts": "javascript",
                    ".tsx": "javascript", ".rs": "rust", ".go": "go", ".java": "java",
                    ".php": "php", ".rb": "ruby", ".cs": "dotnet", ".html": "web"}
_CODE_STACKS = {"python", "javascript", "rust", "go", "java", "php", "ruby", "dotnet"}

# Higher base scores mean stronger task-intent matches; these are ranking points,
# not calibrated probabilities. Keep mappings small and explain every match.
_RULES = (
    ("aec-linux-diagnostics", 12, ("pop os lemot", "pop os slow", "pop os lambat", "pop os freeze", "linux slow", "linux lemot",
        "linux troubleshooting", "linux diagnostics", "linux memory pressure", "linux performance",
        "linux service failed", "systemd service", "journalctl", "linux boot", "linux hang",
        "linux disk full", "disk linux penuh", "linux lambat", "linux freeze", "cosmic freeze",
        "linux gagal boot", "service linux gagal", "optimasi linux", "optimize linux",
        "linux resource pressure", "linux oom", "linux swap", "linux driver issue",
        "linux network interface", "active linux interface", "check which linux interface is active",
        "read only filesystem", "read-only filesystem", "filesystem is read-only", "filesystem readonly",
        "mount read-only", "mount is read-only", "mount is read only", "read-only mount",
        "ntfs mount read only", "ntfs mount status", "cannot write to linux mount", "linux drive read-only",
        "check mount options", "linux rw mount",
        "linux storage mount", "writes fail on mount", "mount permissions on linux",
        "linux mount", "ntfs supports read/write", "ntfs read/write",
        "mount ntfs linux", "ntfs linux mount", "mount failed writes", "mount write fails",
        "filesystem hanya-baca", "filesystem hanya baca", "mount read-only linux", "mount linux rw",
        "cek status mount", "status filesystem linux", "penulisan gagal di mount", "izin mount linux",
        "hdd tidak bisa ditulis", "hdd hanya bisa dibaca", "hdd read-only", "mount gagal ditulis",
        "gagal ditulis dari mount", "mount yang gagal ditulis",
        "linux mount read only status", "linux mount is read only", "linux ntfs read write",
        "ntfs supports read write", "ntfs supports read and write", "linux mount status",
        "interface jaringan linux", "antarmuka jaringan linux", "jaringan linux",
        "cek interface jaringan linux", "cek interface aktif")),
    ("aec-dev-environment", 12, ("build fails only in ci", "works locally but fails in ci",
        "build fails in ci", "ci only failure", "developer environment", "dev environment",
        "toolchain mismatch", "dependency conflict", "interpreter mismatch", "wrong interpreter",
        "python version mismatch", "versi python beda", "beda versi python", "build gagal di ci",
        "terminal dan vs code", "beda environment", "dependency bentrok", "konflik dependensi",
        "ide and terminal differ", "missing dependency", "command not found")),
    ("aec-skill-gap", 9, ("skill gap", "missing capability", "missing skill", "what skill is missing",
                          "skill yang kurang", "skill yang belum ada", "kebutuhan skill baru",
                          "skill apa yang kurang", "skill apa yang belum ada")),
    ("aec-career-profile", 9, ("review my resume", "review a resume", "resume review", "resume feedback",
                               "resume score", "resume critique", "improve my resume", "make my resume stronger",
                               "strengthen my resume", "update my resume", "edit my resume", "rewrite my resume",
                               "tailor my resume", "cv", "career profile", "linkedin profile", "riwayat karier",
                               "profil karier", "portofolio teknis", "lamaran kerja")),
    ("linkedin-profile-editor", 11, ("linkedin profile editor", "edit linkedin profile",
                                      "optimize linkedin profile", "linkedin headline", "linkedin summary",
                                      "linkedin about section", "review linkedin profile", "profil linkedin",
                                      "edit profil linkedin", "perbaiki profil linkedin", "judul linkedin",
                                      "ringkasan linkedin", "bagian tentang linkedin", "review profil linkedin")),
    ("aec-project-discovery", 8, ("onboard this project", "discover this project", "unfamiliar repository",
                                  "project discovery", "assess this repository", "adopt this project",
                                  "fresh or continuing project", "fresh or existing project",
                                  "fresh / continue", "fresh/continue", "fresh atau lanjutan",
                                  "fresh maupun lanjutan", "mau fresh / continue",
                                  "determine project lifecycle", "project lifecycle", "continuing project",
                                  "fresh project",
                                  "project fresh", "project lanjutan", "project berlanjut",
                                  "proyek fresh", "proyek lanjutan", "tentukan apakah project",
                                  "klasifikasi project", "klasifikasi proyek",
                                  "pahami project ini", "kenali repository ini", "pelajari project ini",
                                  "baca repository", "onboard repository", "telusuri repo ini",
                                  "pahami struktur project", "jelajahi repository")),
    ("aec-product-requirements", 8, ("product requirements", "product scope", "write a prd", "user stories",
                                     "product specification", "feature requirements", "kebutuhan produk",
                                     "build a fresh project from requirements",
                                     "create a fresh project from requirements",
                                     "fresh project from user requirements",
                                     "fresh project from user-approved requirements",
                                     "mau fresh / continue",
                                     "fresh harus dibuat sesuai requirement",
                                     "fresh dibuat sesuai requirement", "fresh sesuai requirement",
                                     "fresh project sesuai requirement", "project fresh sesuai requirement",
                                     "buat project sesuai requirement", "buat proyek sesuai requirement",
                                     "buat project berdasarkan requirement", "buat proyek berdasarkan requirement",
                                     "project baru sesuai requirement", "proyek baru sesuai requirement",
                                     "implementasi sesuai requirement", "implementasi berdasarkan requirement",
                                     "sesuai requirement pengguna",
                                     "buat prd", "user story", "ide produk", "kebutuhan pengguna",
                                     "spesifikasi produk", "spesifikasi fitur", "persyaratan produk",
                                     "kriteria sukses", "cerita pengguna")),
    ("aec-architecture", 11, ("architecture", "architectural", "system design", "api design", "data model",
                              "algorithm", "algorith", "algoritme", "algoritma",
                              "skill routing algorithm", "skill-routing algorithm",
                              "algoritme routing skill", "algoritma routing skill",
                              "scaling design", "reliability design", "skill routing", "skill-routing",
                              "skill router", "multi-agent workflow", "multi-agent orchestration",
                              "coordinator-led workflow", "coordinator-first agent workflow",
                              "client-native agent support", "agent support across cli and vscode",
                              "workflow multi-agent", "alur multi-agent", "orkestrasi multi-agent",
                              "alur kerja koordinator dan subagent",
                              "project-aware routing", "arsitektur", "rancangan sistem", "desain sistem",
                              "alur sistem", "pemetaan skill", "memetakan skill", "petakan semua skill",
                              "rute skill", "routing skill", "mapping all skills", "map all skills",
                              "map of the existing aec skills", "map of existing skills",
                              "map existing aec skills", "existing aec skill map", "existing skill map",
                              "skill routing map", "skill usage map", "mermaid skill map",
                              "installed skill inventory", "installed skill catalog",
                              "map every installed skill", "map each external skill",
                              "map all installed skills", "detail every installed skill",
                              "detailed mermaid skill map", "map each installed skill",
                              "mermaid from existing skills", "mermaid dari skill existing",
                              "usage likelihood of skills", "likelihood of skill use", "chance of skill usage",
                              "map semua skill", "mapping semua skill", "pemetaan semua skill",
                              "detail semua skill yang sudah terinstall",
                              "detail semua skill yang terinstall", "detail semua skill terpasang",
                              "petakan setiap skill external", "petakan tiap skill eksternal",
                              "peta setiap skill eksternal", "skill eksternal aec terpetakan",
                              "skill external aec terpetakan", "setiap skill eksternal aec",
                              "peta skill yang ada", "peta skill aec", "buat peta skill",
                              "peluang terpakainya skill", "peluang penggunaan skill", "kemungkinan skill dipakai",
                              "chance terpakai", "chance terpakainya", "peluang terpakai",
                              "skill sesuai intent", "all relevant skills", "semua skill relevan",
                              "semua skill yang sesuai", "panggil semua skill",
                              "beradaptasi sesuai case", "berdasarkan case",
                              "sesuai case", "automatic skill routing", "auto-running skill",
                              "auto running skill", "skill prediction", "agent ecosystem core",
                              "skill orchestrator", "ecosystem orchestrator", "orchestrator", "orchestration",
                              "orchestrate skills", "orchestrate compatible skills", "combine compatible skills",
                              "compose skills", "skill composition", "skill compatibility", "compatible skills",
                              "skill ecosystem bridge", "orkestrator", "orkestrasi skill", "mengorkestrasi skill",
                              "ekosistem agent", "ekosistem skill", "menggabungkan skill", "gabungkan skill",
                              "skill digabungkan", "skill di gabungkan", "kombinasi skill", "komposisi skill",
                              "kompatibilitas skill", "skill kompatibel", "routing otomatis", "route otomatis")),
    ("aec-engineering-governance", 9, ("engineering governance", "coordinate engineering work", "approval gates",
                                       "requirements traceability", "session handoff", "engineering workflow",
                                       "tata kelola engineering", "persetujuan engineering", "serah terima sesi",
                                       "alur kerja engineering", "aturan engineering",
                                       "proses persetujuan", "lacak persyaratan")),
    ("aec-desktop-bridge", 9, ("desktop application", "desktop app", "operate the desktop", "desktop automation",
                                "gui automation", "native app interaction", "computer use", "desktop bridge",
                                "browser automation", "remote browser", "control chrome", "chrome automation",
                                "telegram web", "web browser control", "open a website", "open a web page",
                                "visit a website", "check this website", "open the site", "inspect in chrome",
                                "inspect in browser", "interact with website", "whatsapp web",
                                "workspace write bridge", "workspace write", "workspace.write",
                                "workspace write client permission", "sandbox is read only",
                                "sandbox is read-only", "sandbox read-only", "sandbox read only",
                                "client write permission", "native per call approval",
                                "probe workspace write", "inspect the vs code window", "inspect vscode window",
                                "click the allow dialog", "click its allow dialog", "native allow dialog",
                                "otomasi desktop", "operasikan aplikasi desktop", "klik aplikasi desktop",
                                "ambil screenshot layar", "kontrol browser", "kendalikan browser",
                                "otomasi browser", "buka website", "buka situs", "buka halaman web",
                                "gunakan browser", "buka browser", "buka chrome", "cek website",
                                "kunjungi situs", "remote browser", "browser aec", "kendali chrome",
                                "buka telegram web", "kontrol telegram web", "buka whatsapp web")),
    ("aec-security-performance", 8, ("security", "performance", "cpu usage",
                                      "memory usage", "latency", "bottleneck", "vulnerability",
                                      "performa", "penggunaan cpu", "penggunaan memori", "lambat", "cepat",
                                      "keamanan", "kerentanan", "celah keamanan", "kinerja",
                                      "third-party license", "third party license", "third-party licenses",
                                      "third party licenses", "third-party skills", "third party skills",
                                      "third-party skill license", "third-party skill licenses",
                                      "third party skill license", "third party skill licenses",
                                      "third-party licensing", "third party licensing",
                                      "upstream license", "upstream licenses", "license boundary",
                                      "licensing boundary", "license provenance", "licensing provenance",
                                      "license provenance audit", "license audit", "rights provenance",
                                      "license ownership", "preserve their license",
                                      "without changing the license", "without touching the license",
                                      "hak lisensi", "batas lisensi", "lisensi pihak ketiga", "licensi pihak ketiga",
                                      "lisensi orang lain", "licensi orang lain", "lisensi skill pihak ketiga",
                                      "lisensi third party", "licensi third party", "skill pihak ketiga",
                                      "audit lisensi", "audit hak", "asal-usul lisensi", "kepemilikan lisensi",
                                      "hak pihak ketiga",
                                      "skills pihak ketiga", "tanpa menyentuh lisensinya",
                                      "pertahankan lisensi pihak ketiga", "jaga lisensi pihak ketiga",
                                      "third partynya",
                                      "portable", "portablenya", "portability", "portabel", "portabilitas",
                                      "bisa dipakai lintas perangkat", "bisa digunakan di semua perangkat",
                                      "cross-platform",
                                      "cross platform", "lintas platform", "lintas perangkat", "mac and windows",
                                      "mac dan windows", "all devices")),
    ("systematic-debugging", 9, ("debug", "bug", "crash", "error", "failing", "failure", "broken",
                                 "not working", "unexpected behavior", "unexpected behaviour", "debugging",
                                 "gagal", "tidak berfungsi", "kenapa bisa", "cari penyebab", "perbaiki bug",
                                 "cari akar masalah", "aplikasi bermasalah", "aplikasi crash",
                                 "cari bug", "tidak berjalan")),
    ("mattpocock-diagnosing-bugs", 12, ("difficult bug", "hard to diagnose", "repeated failed fixes",
                                        "diagnose why", "diagnose the cause", "retry budget exhausted",
                                        "retry limit exhausted", "retries are exhausted",
                                        "find the root cause", "identify the root cause", "root cause analysis",
                                        "find root cause", "temukan akar masalah", "identifikasi akar masalah",
                                        "root cause is unclear", "multiple unsuccessful attempts",
                                        "cause is still uncertain", "cause still uncertain", "several failed repairs",
                                        "several attempts failed", "why fixes keep failing",
                                        "graphify retries fail after several repairs",
                                        "graphify retries stay blocked after repeated fixes",
                                        "difficult performance regression", "bug sulit didiagnosis",
                                        "diagnosa kenapa", "cari akar penyebab", "penyebab belum jelas",
                                        "perbaikan berulang gagal", "akar masalah belum jelas",
                                        "akar masalahnya belum jelas", "beberapa perbaikan gagal",
                                        "retry tetap gagal", "retry gagal berulang",
                                        "flaky test", "flaky tests", "test is flaky", "tests are flaky",
                                        "test flakes", "tests flake", "test fails intermittently",
                                        "intermittent test failure", "sporadic test failure",
                                        "test keeps failing", "tes kadang gagal", "tesnya kadang gagal",
                                        "tes gagal sesekali", "test tidak konsisten", "tes tidak konsisten")),
    ("diagnosing-superpowers", 10, ("why did the skill not fire", "skill did not fire", "superpowers session",
                                     "repeated work in this session", "why did this take so long",
                                     "skill tidak terpanggil", "kenapa skill tidak dipakai",
                                     "skill tidak aktif", "why did the skill never show up",
                                     "why did the skill never appear", "skill never showed up",
                                     "skill never appeared", "kenapa skill tidak muncul",
                                     "skill tidak pernah muncul", "kenapa skill tidak pernah keluar",
                                     "skill tidak pernah keluar", "why did the skill never come out",
                                     "skill never came out", "skill itu tidak pernah muncul",
                                     "kenapa skill itu tidak pernah muncul",
                                     "kenapa skill itu tidak pernah keluar",
                                     "codex session crashes", "claude session crashes", "client session crashes",
                                     "session repeatedly crashes", "session keeps crashing", "session loses context",
                                     "sesi codex crash", "sesi claude crash", "sesi terus crash",
                                     "sesi berulang kali crash", "sesi kehilangan konteks")),
    ("aec-uiux-browser", 8, ("ui", "ux", "frontend", "front-end", "accessibility", "responsive",
                             "browser layout", "keyboard navigation", "visual review", "tampilan",
                             "aksesibilitas", "navigasi mobile", "antarmuka", "tampilan aplikasi",
                             "responsif", "cek browser", "navigasi keyboard", "pengalaman pengguna",
                             "tampilan pengguna")),
    ("design-taste-frontend", 7, ("visual design", "web design", "landing page", "page layout", "responsive",
                                  "design direction", "make it look", "frontend design", "desain visual",
                                  "arah visual", "tampilan halaman", "desain antarmuka", "desain halaman")),
    ("aec-quality-assurance", 8, ("test", "tests", "testing", "verify", "verification", "verifikasi",
                                   "qa", "passed",
                                   "zero failures", "zero errors", "0 failures", "0 errors", "tes", "uji",
                                   "pastikan lulus", "sudah lulus", "jalankan test", "review this code",
                                   "review code", "review kode", "code review", "review these changes",
                                   "review these code changes", "review this diff", "provide a code review",
                                   "review kode ini", "tinjau perubahan kode", "tinjau diff ini",
                                   "akurasi", "akurat", "accuracy", "accurate",
                                   "analyze the existing skill", "review existing skills", "audit skills",
                                   "evaluasi skill", "audit skill", "right skill", "correct skill", "relevant skill", "picks the right skills",
                                   "selects the right skills", "make sure the skill", "skill selection is correct",
                                   "didn't break anything", "did not break anything", "didnt break anything",
                                   "cek perubahan ini", "jangan sampai ada yang rusak", "jangan ada yang rusak",
                                   "skill yang tepat", "skill yang benar", "pastikan pilihan skill",
                                   "pastikan skill yang dipilih", "memastikan pilihan skill",
                                   "prediksi", "prediction", "pastikan routing", "pastikan",
                                   "akurasi 100 persen", "tanpa gagal", "nol error", "0 gagal",
                                   "buktikan hasil", "task is finished", "task is complete",
                                   "close out this task", "task closeout", "task close-out",
                                   "check acceptance evidence", "record task results",
                                   "tugas selesai", "tugas sudah selesai", "tutup task",
                                   "cek bukti penerimaan", "catat hasil task", "catat hasil tugas")),
    ("verification-before-completion", 10, ("verify before completion", "confirm it passed", "prove it works",
                                            "evidence for completion", "final verification", "bukti selesai",
                                            "verifikasi akhir", "cek sebelum selesai", "buktikan berhasil")),
    ("test-driven-development", 12, ("regression test", "test-driven", "test driven", "failing test first",
                                      "feature test", "behavior change test", "behaviour change test",
                                      "tes dulu", "test dulu", "buat tes sebelum implementasi", "tulis tes dulu",
                                      "mulai dari tes", "mulai dari test")),
    ("aec-release-readiness", 8, ("release", "deploy", "deployment", "publish", "ship", "production ready",
                                   "ready to release", "siap rilis", "rilis", "deploy ke production",
                                   "siap publish", "siap diluncurkan", "siap produksi", "release readiness",
                                   "publication readiness", "kesiapan publikasi", "kesiapan rilis",
                                   "layak dipublikasikan", "siap untuk dipublikasikan")),
    ("aec-context-efficiency", 8, ("chat history", "conversation history", "compact", "context window", "tokens",
                                    "chat memory", "recall old chats", "riwayat chat", "memori chat",
                                    "hemat token", "ringkas konteks", "riwayat percakapan", "memori percakapan",
                                    "ringkas obrolan", "ringkasan obrolan", "panggil chat lama",
                                    "chat lama", "obrolan lama", "menghemat token",
                                    "context efficiency", "context-efficient", "token efficiency",
                                    "token usage efficiency", "token usage", "optimize context",
                                    "reduce context", "avoid repeated context", "compact context",
                                    "context budget", "efisiensi konteks", "efisiensi penggunaan konteks",
                                    "optimalkan konteks", "ringkas konteks berulang", "kurangi konteks berulang",
                                    "hemat penggunaan token", "optimalkan penggunaan token")),
    ("aec-image-generation", 8, ("generate an image", "image generation", "create an image", "edit an image",
                                 "edit this image", "create an illustration", "visual asset",
                                 "generate an illustration", "buat ilustrasi", "hasilkan gambar",
                                 "buat gambar", "edit gambar", "hasilkan ilustrasi")),
    ("graphify", 8, ("knowledge graph", "graphify", "trace code relationships", "query the project graph",
                      "graf pengetahuan", "hubungan antar kode", "kueri graph proyek")),
    ("cli-hub-meta-skill", 9, ("agent-native cli", "find a cli", "discover cli tools", "recommend a cli",
                                "cli integration", "cari cli", "temukan cli", "pilih cli yang sesuai",
                                "cari command line tool", "cari alat cli")),
    ("using-superpowers", 9, ("use the superpowers workflow", "using superpowers", "superpowers skill workflow",
                               "superpowers skills workflow", "superpowers skills",
                               "mulai dengan alur superpowers", "pakai skill superpowers",
                               "alur kerja superpowers")),
    ("reverse-engineer-anything", 10, ("reverse engineer this app", "reverse engineer an application",
                                        "reverse engineer this application", "reverse engineer mobile application",
                                        "reverse engineer mobile app", "reverse engineer shipped application",
                                        "reverse engineer this shipped mobile application",
                                        "reverse engineer website", "analyze shipped app behavior",
                                        "rekayasa balik aplikasi", "analisis perilaku aplikasi", "reverse engineering")),
    ("ui-ux-pro-max", 12, ("ui-ux pro max", "ui ux pro max", "ui/ux pro max", "use ui ux pro max",
                             "gunakan ui ux pro max", "pakai ui ux pro max")),
    ("writing-plans", 9, ("make a plan", "planning", "implementation plan", "step-by-step plan", "plan the work",
                           "buat rencana", "susun rencana", "rencana implementasi", "rencana kerja",
                           "susun langkah", "buat plan")),
    ("brainstorming", 9, ("brainstorm", "brainstorm ideas", "explore options", "generate ideas", "curah ide",
                           "cari ide", "brainstorm ide", "curah pendapat", "cari gagasan", "eksplorasi ide")),
    ("executing-plans", 10, ("execute the approved plan", "execute this plan", "execute implementation plan",
                              "implement this plan inline", "kerjakan rencana ini", "jalankan rencana",
                              "eksekusi rencana")),
    ("dispatching-parallel-agents", 10, ("parallel agents", "parallelize independent tasks", "independent tasks in parallel",
                                          "dispatch agents", "kerjakan secara paralel dengan agent",
                                          "tugas independen paralel", "jalankan beberapa agent")),
    ("subagent-driven-development", 11, ("subagent-driven development", "subagent", "subagents",
                                          "sub agent", "sub agents", "sub-agent", "sub-agents",
                                          "execute the plan with subagents", "implement with subagents",
                                          "delegate to a subagent", "delegate work to a subagent",
                                          "assign a subagent", "subagent per task", "gunakan subagent",
                                          "pakai subagent", "tugaskan subagent",
                                          "delegasikan tugas ke subagent", "jalankan rencana dengan subagent")),
    ("finishing-a-development-branch", 9, ("finish this branch", "finish the development branch", "finish this development branch", "merge or archive this branch",
                                            "integrate the completed branch", "selesaikan branch ini")),
    ("using-git-worktrees", 9, ("create a worktree", "isolated worktree", "git worktree", "worktree isolation",
                                 "buat worktree", "worktree terpisah")),
    ("requesting-code-review", 10, ("request a code review", "ask for code review", "get a code review before merge",
                                     "prepare a bounded review request", "prepare a code review request",
                                     "request another reviewer", "ask another reviewer", "bounded request for another reviewer",
                                     "minta code review", "minta review kode", "minta ditinjau",
                                     "siapkan permintaan review kode", "minta reviewer lain", "permintaan review terbatas")),
    ("receiving-code-review", 10, ("received code review", "review feedback", "reviewer comment", "review suggestion",
                                    "respond to code review", "menanggapi feedback review",
                                    "menerima komentar code review", "menanggapi code review",
                                    "tanggapi komentar code review", "tanggapi feedback review",
                                    "menanggapi masukan reviewer")),
    ("writing-skills", 9, ("write a skill", "create a skill", "skill instruction", "author a skill",
                            "buat skill", "tulis skill", "instruksi skill", "skill baru", "aturan skill")),
    ("antislop", 9, ("avoid ai slop", "anti-slop", "anti slop", "ai-generated copy", "sounds generic",
                      "make this copy sound natural", "terdengar seperti ai", "hindari tulisan ai",
                      "copy terdengar generik")),
    ("ponytail", 9, ("smallest change", "keep this minimal", "keep it minimal", "keep the change minimal",
                      "smallest code fix", "minimal code fix", "smallest complete change",
                      "smallest complete fix", "minimal implementation", "smallest implementation",
                      "don't overengineer", "do not overengineer", "change as little code as possible",
                      "simplest solution", "yagni", "be lazy", "jangan overengineer", "perubahan paling kecil",
                      "solusi paling sederhana", "jangan terlalu rumit", "perbaikan kode paling kecil",
                      "perbaikan kode terkecil", "perbaikan kode sekecil mungkin",
                      "perubahan kode paling kecil", "implementasi paling sederhana",
                      "implementasi sekecil mungkin")),
    ("aec-implementation", 9, ("implement", "build a feature", "build a tool", "build an app",
                                "build the app", "build a prototype", "build me an app",
                                "refactor", "add feature", "new feature", "code change",
                                "edit the code", "modify the code", "implementasikan", "buat fitur",
                                "tambah fitur", "tambahkan fitur", "ubah kode", "perbaiki kode",
                                "implementasi fitur", "buat fungsi", "ubah code", "fix the bug", "fix a bug",
                                "fix bug", "perbaiki bug", "smallest code fix", "minimal code fix",
                                "smallest complete fix", "minimal implementation", "perbaikan kode paling kecil",
                                "perbaikan kode terkecil", "perubahan kode paling kecil",
                                "implementasi paling sederhana",
                                "optimize the skill", "optimise the skill", "optimize skill routing",
                                "optimize the skill-routing algorithm", "optimize algorith",
                                "update the skill router", "update skill router", "improve the skill router",
                                "update routing algorithm", "optimalkan skill", "optimalkan algoritme",
                                "optimalkan algoritma", "perbarui router", "perbarui router skill",
                                "perbarui skill router",
                                "perbarui algoritme routing skill", "tingkatkan router skill")),
)
_UNAVAILABLE_SKILL_NAME_ALIASES = {
    "ui-ux-pro-max": ("ui ux pro max", "ui/ux pro max"),
}
_SKILL_NAME_ALIASES = {
    "mattpocock-diagnosing-bugs": ("matt pocock", "matt pocock diagnosing bugs"),
    "ponytail": ("pony tail", "pony-tail"),
}
# Keep dependency order independent from trigger-score and phrase order. A
# failing test can match both debugging and QA; the QA recommendation still
# belongs after an explicitly requested implementation/fix. Every available
# skill has an explicit phase; this orders only supporting recommendations.
_WORKFLOW_PHASE = {
    "aec-project-discovery": 0,
    "aec-product-requirements": 0,
    "aec-architecture": 0,
    "aec-context-efficiency": 0,
    "aec-skill-gap": 0,
    "aec-engineering-governance": 0,
    "brainstorming": 0,
    "writing-plans": 0,
    "using-git-worktrees": 0,
    "using-superpowers": 0,
    "graphify": 0,
    "aec-linux-diagnostics": 1,
    "aec-dev-environment": 1,
    "systematic-debugging": 1,
    "mattpocock-diagnosing-bugs": 1,
    "diagnosing-superpowers": 1,
    "aec-security-performance": 1,
    "cli-hub-meta-skill": 1,
    "reverse-engineer-anything": 1,
    "ponytail": 2,
    "aec-implementation": 2,
    "executing-plans": 2,
    "subagent-driven-development": 2,
    "dispatching-parallel-agents": 2,
    "test-driven-development": 2,
    "aec-uiux-browser": 2,
    "design-taste-frontend": 2,
    "aec-desktop-bridge": 2,
    "aec-image-generation": 2,
    "aec-career-profile": 2,
    "linkedin-profile-editor": 2,
    "writing-skills": 2,
    "antislop": 2,
    "aec-quality-assurance": 3,
    "verification-before-completion": 3,
    "receiving-code-review": 3,
    "requesting-code-review": 3,
    "aec-release-readiness": 4,
    "finishing-a-development-branch": 4,
    "ui-ux-pro-max": 2,
}
_WORKFLOW_PHASE_NAMES = {
    0: "orient",
    1: "investigate",
    2: "design_or_implement",
    3: "verify_or_review",
    4: "release_or_close",
}
_WEB_INTENT = {"ui", "ux", "frontend", "front-end", "accessibility", "responsive", "browser", "layout",
               "web design", "landing page", "keyboard navigation", "aksesibilitas", "antarmuka", "responsif"}
_CODE_INTENT = {"implement", "build", "refactor", "add feature", "new feature", "code change", "edit the code",
                "modify the code", "regression test", "test-driven", "test driven", "buat fitur", "ubah kode",
                "implementasi fitur", "perbaiki kode", "code fix", "smallest code fix", "minimal code fix",
                "minimal implementation", "perbaikan kode", "perubahan kode", "implementasi paling sederhana"}
_EXPLICIT_SKILL_ACTION = (
    "use", "using", "apply", "follow", "load", "invoke", "run", "select", "activate", "read",
    "keep", "make use of", "retain", "preserve", "maintain", "choose", "set",
    "route to", "pakai", "gunakan", "terapkan", "ikuti", "aktifkan", "baca", "panggil",
    "tetap", "jadikan", "pertahankan", "pilih",
)
_NEGATED_SKILL_ACTION_RE = re.compile(
    r"\b(?:don't|do not|never|avoid|without|not|jangan|tidak(?:\s+usah)?|enggak|nggak)\b"
    r"[^.!?,;]{0,48}\b(?:use|using|apply|follow|load|invoke|run|select|activate|read|"
    r"keep|make\s+use\s+of|retain|preserve|maintain|choose|set|route\s+to|pakai|gunakan|terapkan|ikuti|"
    r"aktifkan|baca|panggil|tetap|jadikan|pertahankan|pilih)\b[^.!?,;]{0,48}$"
)
_NEGATED_TRIGGER_PREFIX_RE = re.compile(
    r"\b(?:do\s+not|don't|never|no|avoid|without|jangan|tidak|enggak|nggak|bukan)\s+"
    r"(?:(?:to|use|using|apply|follow|load|invoke|run|select|activate|read|implement|build|"
    r"create|change|modify|edit|alter|write|add|touch|execute|fix|install|delete|remove)\s+)?$"
)


def _contains(text, phrase):
    normalized_phrase = _normalize_text(phrase)
    return re.search(r"(?<!\w)" + re.escape(normalized_phrase) + r"(?!\w)", text) is not None


_UI_SKILL_NAMES = {"aec-uiux-browser", "design-taste-frontend"}
_DESKTOP_SKILL_NAME = "aec-desktop-bridge"
_DESKTOP_ACTION = (
    "open a website", "open the site", "open a web page", "visit a website", "check this website",
    "inspect in chrome", "inspect in browser",
    "open the page in a browser", "use the desktop app", "desktop application", "desktop app",
    "gui automation", "native app interaction", "computer use", "interact with website",
    "browser automation", "desktop automation", "operate the desktop",
    "control chrome", "open chrome", "open browser", "take a screenshot", "click the app",
    "workspace write bridge", "workspace write", "workspace.write", "workspace write client permission",
    "sandbox is read only", "sandbox is read-only", "sandbox read-only", "sandbox read only",
    "client write permission", "native per call approval", "probe workspace write",
    "inspect the vs code window", "inspect vscode window", "click the allow dialog",
    "click its allow dialog", "native allow dialog",
    "buka website", "buka situs", "buka halaman web", "kunjungi situs", "gunakan browser",
    "buka browser", "buka chrome", "kontrol browser", "kendalikan browser", "otomasi browser",
    "otomasi desktop", "operasikan aplikasi desktop", "klik aplikasi desktop", "ambil screenshot layar",
)
_SKILL_SESSION_FAILURE = (
    "skill did not fire", "skill never appeared", "skill never showed up", "skill not activated",
    "skill not loaded", "skill tidak terpanggil", "skill tidak pernah muncul", "skill tidak aktif",
    "skill tidak terbuka", "why did this take so long", "why is it so expensive",
    "why did the skill not fire", "why did the skill never fire", "why did the skill never come out",
    "why did the skill never appear", "why did the skill never show up", "why did the skill not show up",
    "kenapa skill itu tidak pernah muncul", "kenapa skill tidak pernah keluar",
    "kenapa skill tidak muncul", "skill itu tidak pernah muncul",
    "repeated work in this session", "superpowers session", "what is it doing",
    "codex session crashes", "claude session crashes", "client session crashes",
    "session repeatedly crashes", "session keeps crashing", "session loses context",
    "sesi codex crash", "sesi claude crash", "sesi terus crash",
    "sesi berulang kali crash", "sesi kehilangan konteks",
)
_HOST_DIAGNOSTIC_CUES = (
    "linux mount", "ntfs", "read-only mount", "filesystem is read-only",
    "systemd", "journalctl", "linux boot", "linux disk", "hdd read-only",
)
_DEEP_DIAGNOSIS_CUES = (
    "root cause", "difficult bug", "hard to diagnose", "repeated failed fixes",
    "multiple unsuccessful attempts", "retry budget exhausted", "retry limit exhausted",
    "several failed repairs", "several attempts failed", "cause is still uncertain",
)
_UI_WORK_ACTION_RE = re.compile(
    r"\b(?:make|build|create|design|implement|fix|update|change|improve|review|inspect|audit|"
    r"test|check|navigate|develop|redesign|buat|bikin|desain|implementasikan|perbaiki|ubah|"
    r"tingkatkan|tinjau|cek|uji)\b"
)
_UI_ROUTER_META_RE = re.compile(
    r"\b(?:skill\s+(?:routing|router|activation|matching|match|recommendation)|"
    r"routing\s+algorithm|router\s+(?:bug|regression|false positive)|"
    r"false\s+(?:ui|frontend|front\s?end)\s+skill\s+(?:activation|match|route))\b"
)
_UI_ARTIFACT_RE = re.compile(
    r"\b(?:layout|interface|component|page|screen|accessibility|a11y|responsive|typography|"
    r"color\s+palette|button|form|dashboard|wireframe|prototype|design\s+system|visual\s+design|"
    r"navigation\s+menu|modal|animation|icon|spacing)\b"
)
_PRIMARY_SKILL_ROLE_RE = re.compile(r"\b(?:primary|main|lead|foremost|utama|andalan)\b")


def _conditional_ui_policy_mention(segment):
    """Suppress UI policy/router mentions unless the prompt describes UI work."""
    normalized = _normalize_text(segment)
    router_meta = bool(_UI_ROUTER_META_RE.search(normalized))
    concrete_ui_work = bool(
        _UI_ARTIFACT_RE.search(normalized)
        or re.search(
            r"\b(?:build|create|design|implement|redesign|improve|fix)\s+"
            r"(?:a\s+|an\s+|the\s+|this\s+)?(?:ui|ux|frontend|front\s?end|interface)\b",
            normalized,
        )
    )
    if router_meta and not concrete_ui_work:
        return True
    policy_mention = (
        re.search(r"\b(?:keep|retain|preserve|leave|maintain|tetap|pertahankan|biarkan)\b", normalized)
        and re.search(r"\b(?:frontend|front\s?end|front-end|ui(?:/ux)?|ux)\b", normalized)
        and re.search(r"\b(?:available|enabled|installed|unchanged|intact|supported|tersedia|aktif)\b", normalized)
    )
    # "visual design" is a noun phrase in availability policy, not an action.
    # Keep a real leading action such as "design a visual design system" visible.
    action_text = re.sub(r"\bvisual[\s-]+design\b", "visual_design", normalized)
    return bool(policy_mention and not _UI_WORK_ACTION_RE.search(action_text))


def _explicit_primary_skill_request(segment, skill_name):
    """Recognize a named skill explicitly assigned the primary or lead role."""
    aliases = {skill_name, skill_name.replace("-", " ").replace(":", " "),
               *_SKILL_NAME_ALIASES.get(skill_name.casefold(), ())}
    normalized = _normalize_text(segment)
    for alias in aliases:
        match = re.search(r"(?<![\w-])" + re.escape(_normalize_text(alias)) + r"(?![\w-])", normalized)
        if not match:
            continue
        nearby = normalized[max(0, match.start() - 56):min(len(normalized), match.end() + 72)]
        if _PRIMARY_SKILL_ROLE_RE.search(nearby):
            return True
    return False


def _explicit_skill_request(segment, skill_name):
    """Match a named skill only when the prompt asks the client to use it."""
    aliases = {skill_name, skill_name.replace("-", " ").replace(":", " "),
               *_SKILL_NAME_ALIASES.get(skill_name.casefold(), ())}
    for alias in aliases:
        # A skill name embedded in a hyphenated concept (for example,
        # "Graphify-first") is a mention, not an instruction to load that skill.
        match = re.search(r"(?<![\w-])" + re.escape(_normalize_text(alias)) + r"(?![\w-])", segment)
        if not match:
            continue
        prefix = segment[:match.start()]
        action_pattern = r"\b(?:" + "|".join(re.escape(_normalize_text(item))
                                               for item in _EXPLICIT_SKILL_ACTION) + r")\b"
        action = re.search(action_pattern + r"[^.!?,;]{0,48}$", prefix)
        if action and not _NEGATED_SKILL_ACTION_RE.search(prefix):
            return True
    return False


def _negated_skill_request(segment, skill_name):
    """Detect a named skill specifically preceded by a negated use instruction."""
    aliases = {skill_name, skill_name.replace("-", " ").replace(":", " "),
               *_SKILL_NAME_ALIASES.get(skill_name.casefold(), ())}
    for alias in aliases:
        match = re.search(r"(?<!\w)" + re.escape(_normalize_text(alias)) + r"(?!\w)", segment)
        if match and _NEGATED_SKILL_ACTION_RE.search(segment[:match.start()]):
            return True
    return False


def _normalize_text(text):
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _intent_segments(text):
    """Split explicit request boundaries; support skills require a distinct intent."""
    # The exclamation mark is part of the distribution name, not a sentence boundary.
    text = re.sub(r"\bpop!_os\b", "pop os", text)
    # The dotted capability is one routing term, not two sentence fragments.
    text = re.sub(r"\bworkspace\.write\b", "workspace write", text, flags=re.IGNORECASE)
    pieces = re.split(r"[.!?;,\n]+|\b(?:and then|then|and|also|plus|or|with|dan|atau|serta|dengan|lalu|kemudian|selanjutnya)\b", text)
    return [piece.strip() for piece in pieces if piece.strip()]


_METADATA_STOP_WORDS = {
    "a", "an", "and", "any", "are", "as", "at", "be", "before", "by", "can", "code", "current",
    "do", "does", "for", "from", "in", "into", "is", "it", "its", "of", "on", "or", "our", "own",
    "skill", "that", "the", "their", "them", "this", "through", "to", "use", "used", "using", "when",
    "with", "work", "your", "you", "agent", "ai", "user", "task", "project", "request", "help",
    "aec", "skills", "one", "every", "existing", "each", "all", "case", "section", "sections",
    "yang", "dan", "atau", "untuk", "dari", "dengan", "pada", "dalam", "ini", "itu", "bisa", "dapat",
    "saat", "ketika", "sebuah", "semua", "saya", "gua", "aku", "tolong", "bantu", "agar", "supaya",
    "oleh", "secara", "ke", "di", "nya", "adalah", "buat", "pakai", "gunakan", "membantu", "termasuk",
    "gate", "gates", "only",
}


def _metadata_terms(text):
    return {term for term in re.findall(r"[a-z0-9]+", _normalize_text(text))
            if len(term) > 2 and term not in _METADATA_STOP_WORDS}


def _read_skill_metadata(skill_file, fallback_name):
    """Read bounded SKILL.md frontmatter only; never load workflow instructions."""
    try:
        with Path(skill_file).open("rb") as source:
            raw_lines = []
            bytes_read = 0
            opened = False
            closed = False
            while bytes_read < _MAX_SKILL_METADATA_BYTES:
                line = source.readline(_MAX_SKILL_METADATA_BYTES - bytes_read)
                if not line:
                    break
                bytes_read += len(line)
                raw_lines.append(line)
                delimiter = line.strip().lstrip(b"\xef\xbb\xbf")
                if not opened:
                    if delimiter != b"---":
                        break
                    opened = True
                elif delimiter == b"---":
                    closed = True
                    break
            if not opened or not closed:
                return fallback_name, "", "SKILL.md frontmatter is missing or incomplete"
            text = b"".join(raw_lines).decode("utf-8-sig", errors="replace")
    except OSError:
        return fallback_name, "", "SKILL.md could not be read"
    end = text.find("\n---", 3)
    if end < 0:
        return fallback_name, "", "SKILL.md frontmatter is missing or incomplete"
    header = text[3:end]
    name_match = re.search(r"(?m)^name:\s*(.*?)\s*$", header)
    name = name_match.group(1).strip().strip('"').strip("'") if name_match else fallback_name
    if not _SKILL_NAME_RE.fullmatch(name):
        return name, "", "skill name is not a safe lowercase identifier"
    if name.casefold() != fallback_name.casefold():
        return name, "", "frontmatter name does not match skill directory name"
    description_match = re.search(r"(?ms)^description:\s*(.*?)(?=^[A-Za-z0-9_-]+\s*:|\Z)", header)
    description = ""
    if description_match:
        lines = description_match.group(1).splitlines()
        cleaned = []
        for line in lines:
            value = line.strip()
            if value in {">", ">-", ">+", "|", "|-", "|+"}:
                continue
            if value:
                cleaned.append(value.strip('"').strip("'"))
        description = " ".join(cleaned)
    return name or fallback_name, description, None


def _discover_skill_catalog(skill_roots, max_entries=_MAX_DISCOVERED_SKILLS, excluded_skill_paths=()):
    """Read bounded metadata and report ambiguous or invalid skill identities."""
    if not isinstance(max_entries, int) or isinstance(max_entries, bool) or max_entries < 1:
        raise ValueError("max_entries must be a positive integer")
    discovered = {}
    invalid = []
    seen_skill_files = set()
    truncated = False
    inspected = 0
    excluded = {Path(path).expanduser().resolve() for path in excluded_skill_paths}
    for root in skill_roots:
        try:
            for folder in Path(root).expanduser().iterdir():
                try:
                    if not folder.is_dir() or folder.resolve() in excluded:
                        continue
                except OSError:
                    continue
                if inspected >= max_entries:
                    truncated = True
                    break
                inspected += 1
                try:
                    skill_file = folder / "SKILL.md"
                    if not skill_file.is_file():
                        continue
                    resolved_skill_file = skill_file.resolve()
                    if resolved_skill_file in seen_skill_files:
                        continue
                    seen_skill_files.add(resolved_skill_file)
                    name, description, error = _read_skill_metadata(skill_file, folder.name)
                except OSError:
                    continue
                if error:
                    invalid.append({"name": folder.name, "path": str(skill_file.resolve()), "error": error})
                    continue
                key = name.casefold()
                item = {"name": name, "path": str(resolved_skill_file), "description": description}
                variants = discovered.setdefault(key, {})
                variants[item["path"]] = item
        except (OSError, TypeError):
            continue
        if truncated:
            break
    conflicts = []
    catalog = []
    for variants in discovered.values():
        items = list(variants.values())
        if len(items) > 1:
            conflicts.append({"name": items[0]["name"], "skills": items})
        else:
            catalog.append(items[0])
    catalog.sort(key=lambda item: item["name"].casefold())
    conflicts.sort(key=lambda item: item["name"].casefold())
    invalid.sort(key=lambda item: (item["name"].casefold(), item["path"]))
    return catalog, truncated, conflicts, invalid


def discover_skill_catalog(skill_roots, max_entries=_MAX_DISCOVERED_SKILLS):
    """Compatibility wrapper returning only safe, unambiguous entries."""
    catalog, truncated, _, _ = _discover_skill_catalog(skill_roots, max_entries)
    return catalog, truncated


def _all_skill_roots(project_root, client_skill_roots):
    project_root = Path(project_root)
    is_aec_install = ((project_root / "scripts" / "aec").is_file()
                      and (project_root / "core" / "ENGINEERING_RULES.md").is_file()
                      and (project_root / "manifest.json").is_file())
    relative_roots = (".agents/skills", ".codex/skills", ".claude/skills")
    if not is_aec_install:
        relative_roots += ("skills",)
    local = tuple(project_root / relative for relative in relative_roots)
    return (*local, *client_skill_roots)


def _recommendation_component_context(path, project_root, aec_root, component_index, managed_metadata):
    """Carry component scope beside a route without inferring copyright from location."""
    resolved = Path(path).resolve()
    aec_skills = (Path(aec_root) / "skills").resolve()
    try:
        relative = resolved.relative_to(aec_skills)
    except ValueError:
        relative = None
    if relative and relative.parts:
        name = relative.parts[0].casefold()
        component = component_index.get(name)
        managed = managed_metadata.get(name, {})
        if component:
            scope = component["distribution_scope"]
            license_name = component.get("license") or managed.get("license", "")
            source = component.get("source") or managed.get("source", "")
            source_revision = component.get("source_revision") or managed.get("source_revision", "")
            rights_status = component.get("rights_review_status", "review_required")
            try:
                try:
                    from .skill_manager import _rights_handling
                except ImportError:  # AEC's single-file launcher adds scripts/ to sys.path.
                    from skill_manager import _rights_handling
                rights_status = _rights_handling(
                    name, resolved.parent,
                    managed if scope == "local_external" and managed else component,
                    aec_source=scope in {"aec_bundle", "aec_local_only"},
                )
            except (ImportError, OSError, ValueError):
                rights_status = "review_required"
            if scope == "local_external":
                license_name = managed.get("license") or license_name
                if name in managed_metadata:
                    source = managed.get("source", "")
                    source_revision = managed.get("source_revision", "")
            return {
                "component_scope": scope,
                "creation_origin": component.get("creation_origin", ""),
                "rights_scope": component.get("rights_scope", "unresolved"),
                "rights_review_status": rights_status,
                "license": license_name,
                "source": source,
                "source_revision": source_revision,
            }
        if name in managed_metadata:
            return {"component_scope": "aec_managed_unlisted", "rights_review_status": "review_required",
                    "license": managed.get("license", ""), "source": managed.get("source", ""),
                    "source_revision": managed.get("source_revision", "")}
        return {"component_scope": "unregistered_local", "rights_review_status": "not_reviewed_by_aec"}
    try:
        resolved.relative_to(Path(project_root).resolve())
    except ValueError:
        try:
            from .paths import resolve_external_skills_home
            from .skill_manager import _rights_handling
        except ImportError:  # AEC's single-file launcher adds scripts/ to sys.path.
            from paths import resolve_external_skills_home
            from skill_manager import _rights_handling
        try:
            external_root = resolve_external_skills_home(aec_root)
            name = resolved.parent.name
            managed = managed_metadata.get(name)
            component = component_index.get(name.casefold(), {})
            if managed and resolved.parent.resolve() == (external_root / name).resolve():
                metadata = {**component, **managed}
                scope = component.get("distribution_scope", "aec_managed_external")
                return {
                    "component_scope": scope,
                    "rights_scope": component.get("rights_scope", managed.get("rights_scope", "unresolved")),
                    "rights_review_status": _rights_handling(name, resolved.parent, metadata),
                    "license": managed.get("license", component.get("license", "")),
                    "source": managed.get("source", component.get("source", "")),
                    "source_revision": managed.get("source_revision", component.get("source_revision", "")),
                }
        except (OSError, ValueError):
            pass
        try:
            try:
                from .skill_manager import client_external_evidence_context
            except ImportError:  # AEC's single-file launcher adds scripts/ to sys.path.
                from skill_manager import client_external_evidence_context
            evidence = client_external_evidence_context(aec_root, resolved.parent.name, resolved.parent)
            if evidence:
                context = {
                    "component_scope": "client_external",
                    "rights_scope": evidence.get("rights_scope", "unresolved"),
                    "rights_review_status": evidence.get("rights_review_status", "review_required"),
                }
                for output_key, evidence_key in (("license", "license"),
                                                 ("source", "provenance_source"),
                                                 ("source_revision", "source_revision")):
                    if evidence.get(evidence_key):
                        context[output_key] = evidence[evidence_key]
                return context
        except (ImportError, OSError, ValueError):
            pass
        return {"component_scope": "client_external", "rights_review_status": "not_reviewed_by_aec"}
    return {"component_scope": "project_local", "rights_review_status": "not_reviewed_by_aec"}


def _dynamic_metadata_match(segment, skill):
    name = skill["name"]
    if _contains(segment, name.replace("-", " ")) or _contains(segment, name.replace(":", " ")):
        return 9, [name]
    prompt_terms = _metadata_terms(segment)
    name_terms = _metadata_terms(name.replace("-", " ").replace(":", " "))
    descriptor_terms = _metadata_terms(skill["description"])
    overlap = prompt_terms.intersection(name_terms.union(descriptor_terms))
    if len(overlap) < 2:
        return 0, []
    score = 5 + min(len(overlap), 3) + (1 if overlap.intersection(name_terms) else 0)
    return score, sorted(overlap)[:4]


def _project_profile(project):
    root = Path(project).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"project path is not a directory: {root}")
    known_files = set(_WEB_MARKERS)
    for _, markers in _STACK_MARKERS:
        known_files.update(markers)
    names = {name for name in known_files if (root / name).is_file()}
    directories = {name for name in ("core", "skills", "templates", "scripts") if (root / name).is_dir()}

    stack = [name for name, markers in _STACK_MARKERS if names.intersection(markers)]
    nested_evidence = []
    remaining = _MAX_NESTED_ENTRIES
    for directory in _SHALLOW_CODE_DIRS:
        if remaining <= 0:
            break
        nested = root / directory
        if not nested.is_dir():
            continue
        try:
            for item in nested.iterdir():
                remaining -= 1
                if remaining < 0:
                    break
                if not item.is_file():
                    continue
                language = _EXTENSION_STACK.get(item.suffix.casefold())
                if language:
                    if language not in stack:
                        stack.append(language)
                    nested_evidence.append(f"{directory}/*{item.suffix.casefold()}")
                    break
        except OSError:
            continue
    if names.intersection(_WEB_MARKERS) and "web" not in stack:
        stack.append("web")
    evidence = sorted(name for name in names if name in _WEB_MARKERS or any(name in group for _, group in _STACK_MARKERS))
    aec_layout = {"core", "skills", "templates"}.issubset(directories) and (root / "scripts" / "aec").is_file()
    if aec_layout:
        evidence.extend(("core/", "skills/", "templates/", "scripts/aec"))
    evidence.extend(nested_evidence)
    if aec_layout:
        project_type = "aec"
    elif "web" in stack or "javascript" in stack:
        project_type = "web"
    elif _CODE_STACKS.intersection(stack):
        project_type = "software"
    else:
        project_type = "general"
    instructions = [name for name in ("AGENTS.md", "CLAUDE.md") if (root / name).is_file()]
    return {"path": str(root), "type": project_type, "stack": stack,
            "root_markers": sorted(set(evidence)), "instructions": instructions}


def _validated_graph_evidence(project, graph_evidence):
    """Accept only bounded, in-project source pointers from the selected Graphify query."""
    if graph_evidence is None:
        return []
    if not isinstance(graph_evidence, (list, tuple)):
        return []
    root = Path(project).expanduser().resolve(strict=True)
    validated = []
    seen = set()
    for item in graph_evidence[:8]:
        if not isinstance(item, dict):
            continue
        label, source_file = item.get("label"), item.get("source_file")
        if not isinstance(label, str) or not label or len(label) > 160:
            continue
        if not isinstance(source_file, str) or not source_file or len(source_file) > 240:
            continue
        relative = Path(source_file)
        if relative.is_absolute() or ".." in relative.parts:
            continue
        try:
            source = (root / relative).resolve(strict=True)
            source.relative_to(root)
        except (OSError, ValueError, RuntimeError):
            continue
        if not source.is_file():
            continue
        normalized = relative.as_posix()
        if normalized in seen:
            continue
        seen.add(normalized)
        validated.append({"label": label.strip(), "source_file": normalized})
    return validated


def _graph_support_sources(skill, description, triggers, graph_evidence):
    metadata = _metadata_terms(" ".join((skill, description, *triggers)))
    supported = []
    for evidence in graph_evidence:
        terms = _metadata_terms(evidence["label"] + " " + evidence["source_file"].replace("/", " ").replace("_", " "))
        if len(metadata.intersection(terms)) >= 2:
            supported.append(evidence["source_file"])
    return supported[:3]


_NEGATED_INTENT = re.compile(r"\b(not|no|never|don['’]t|without|jangan|tidak|tanpa|bukan)\b")


def _index_intents(segments, rules, catalog, evidence):
    """Build ephemeral postings. Only a prompt naming a source can borrow its topic."""
    triggers = {}
    for name, (_, _, phrases) in rules.items():
        for phrase in phrases:
            key = re.search(r"\w+", _normalize_text(phrase))
            if key:
                triggers.setdefault(key.group(), []).append((name, phrase))
    hits = {}
    for index, segment in enumerate(segments):
        for word in dict.fromkeys(re.findall(r"\w+", segment)):
            for name, phrase in triggers.get(word, ()):
                if _contains(segment, phrase) and not _negated_trigger(segment, phrase):
                    hits.setdefault(name, []).append((index, phrase))

    postings = {}
    for entry in catalog:
        terms = _metadata_terms(entry["name"] + " " + entry["description"])
        for term in terms:
            postings.setdefault(term, set()).add(entry["name"].casefold())
    bridges = {}
    for index, segment in enumerate(segments):
        if not re.search(r"\b(review|inspect|audit|check|periksa|cek|tinjau)\b", segment):
            continue
        if _NEGATED_INTENT.search(segment):
            continue
        for item in evidence:
            stem = _normalize_text(Path(item["source_file"]).stem)
            if stem in {"readme", "index", "main", "init", "app", "test", "config"} or not _contains(segment, stem):
                continue
            counts = {}
            for term in _metadata_terms(item["label"]) - _metadata_terms(segment):
                for name in postings.get(term, ()):
                    counts[name] = counts.get(name, 0) + 1
            matches = [name for name, count in counts.items() if count >= 2]
            if len(matches) == 1:
                bridges.setdefault(matches[0], []).append((index, item["source_file"]))
    return hits, bridges


def _negated_trigger(segment, phrase):
    """Ignore an action trigger only when a nearby negation governs that phrase."""
    normalized_segment = _normalize_text(segment)
    normalized_phrase = _normalize_text(phrase)
    for match in re.finditer(r"(?<!\w)" + re.escape(normalized_phrase) + r"(?!\w)", normalized_segment):
        if _NEGATED_TRIGGER_PREFIX_RE.search(normalized_segment[:match.start()][-96:]):
            return True
    return False


def _complete_developer_workflow(segments, hits, explicit, excluded):
    """Infer required steps only for a requested change, never from the platform alone."""
    for index, segment in enumerate(segments):
        if index in explicit or _NEGATED_INTENT.search(segment):
            continue
        active = {name for name, matches in hits.items() if any(i == index for i, _ in matches)}
        if "aec-linux-diagnostics" in active:
            continue
        repair = re.search(r"\b(?:fix|repair|perbaiki|benahi)\b", segment)
        if "aec-dev-environment" in active:
            steps = ["aec-quality-assurance"] if repair else []
        elif repair and (active & {"systematic-debugging", "mattpocock-diagnosing-bugs", "aec-implementation"}
                         or re.search(r"\b(?:code|kode|app|aplikasi|api|project|proyek|function|fungsi)\b", segment)):
            diagnosis = "mattpocock-diagnosing-bugs" if "mattpocock-diagnosing-bugs" in active else "systematic-debugging"
            steps = [diagnosis, "aec-implementation", "aec-quality-assurance"]
        elif "aec-implementation" in active:
            steps = ["aec-quality-assurance"]
        else:
            continue
        for name in steps:
            if name not in hits and name not in excluded:
                hits.setdefault(name, []).append((index, "workflow step: " + name))


def recommend_skills(project, task, skill_roots, max_skills=5, include_catalog=False,
                     excluded_skill_paths=(), disabled_skill_names=(), graph_evidence=()):
    """Route prompt intents against installed skill aliases and bounded metadata."""
    started = time.perf_counter()
    if not isinstance(task, str) or not task.strip():
        raise ValueError("task must be a non-empty string")
    if not isinstance(max_skills, int) or isinstance(max_skills, bool) or not 1 <= max_skills <= 5:
        raise ValueError("max_skills must be between 1 and 5")

    profile = _project_profile(project)
    text = _normalize_text(task)
    web_project = "web" in profile["stack"] or "javascript" in profile["stack"]
    code_project = bool(_CODE_STACKS.intersection(profile["stack"]))
    web_task = any(_contains(text, phrase) for phrase in _WEB_INTENT)
    code_task = any(_contains(text, phrase) for phrase in _CODE_INTENT)
    segments = _intent_segments(text)
    catalog, catalog_truncated, discovery_conflicts, invalid_skills = _discover_skill_catalog(
        _all_skill_roots(profile["path"], skill_roots), excluded_skill_paths=excluded_skill_paths
    )
    graph_evidence = _validated_graph_evidence(profile["path"], graph_evidence)
    disabled_names = {name.casefold() for name in disabled_skill_names}
    rules = {name.casefold(): (order, base, triggers)
             for order, (name, base, triggers) in enumerate(_RULES)}
    trigger_hits, bridges = _index_intents(segments, rules, catalog, graph_evidence)
    catalog_names = {entry["name"].casefold() for entry in catalog}
    explicit_trigger_count = sum(name in rules for name in catalog_names)
    metadata_fallback_count = sum(name not in rules and bool(entry["description"])
                                  for name, entry in ((entry["name"].casefold(), entry) for entry in catalog))
    unmapped_without_description_count = sum(name not in rules and not entry["description"]
                                             for name, entry in ((entry["name"].casefold(), entry) for entry in catalog))
    unavailable_trigger_count = sum(name not in catalog_names for name in rules)
    unavailable_requested = []
    for name in rules:
        if name in catalog_names:
            continue
        aliases = _UNAVAILABLE_SKILL_NAME_ALIASES.get(name, ())
        if any(_explicit_skill_request(segment, alias)
               for segment in segments for alias in (name, *aliases)):
            unavailable_requested.append(name)
    unavailable_requested.sort()
    disabled_requested = sorted({
        entry["name"] for entry in catalog
        if entry["name"].casefold() in disabled_names
        and any(_explicit_skill_request(segment, entry["name"]) for segment in segments)
    }, key=str.casefold)
    for name in rules:
        if name not in disabled_names or name in catalog_names:
            continue
        aliases = _UNAVAILABLE_SKILL_NAME_ALIASES.get(name, ())
        if any(_explicit_skill_request(segment, alias)
               for segment in segments for alias in (name, *aliases)):
            disabled_requested.append(name)
    disabled_requested = sorted(set(disabled_requested), key=str.casefold)
    explicit_skill_segments = {}
    negated_skill_segments = {}
    explicit_primary_skills = set()
    for entry in catalog:
        skill_name = entry["name"].casefold()
        for index, segment in enumerate(segments):
            explicit_primary = _explicit_primary_skill_request(segment, skill_name)
            if _explicit_skill_request(segment, skill_name) or explicit_primary:
                explicit_skill_segments.setdefault(index, set()).add(skill_name)
            if explicit_primary:
                explicit_primary_skills.add(skill_name)
            if _negated_skill_request(segment, skill_name):
                negated_skill_segments.setdefault(index, set()).add(skill_name)
    excluded = disabled_names | {name for names in negated_skill_segments.values() for name in names}
    _complete_developer_workflow(segments, trigger_hits, explicit_skill_segments, excluded)
    ranked = []

    for entry in catalog:
        skill = entry["name"]
        if skill.casefold() in disabled_names:
            continue
        rule = rules.get(skill.casefold())
        segment_matches = []
        matches = []
        source = "explicit_trigger"
        base = 0
        if rule:
            order, base, triggers = rule
            segment_matches = trigger_hits.get(skill.casefold(), [])
            matches = list(dict.fromkeys(trigger for _, trigger in segment_matches))
        if not segment_matches and entry["description"] and skill.casefold() not in rules:
            source = "skill_description"
            metadata_hits = [(index, *_dynamic_metadata_match(segment, entry))
                             for index, segment in enumerate(segments)]
            metadata_hits = [(index, score, cues) for index, score, cues in metadata_hits if score]
            if metadata_hits:
                base = max(score for _, score, _ in metadata_hits)
                segment_matches = [(index, "metadata") for index, _, _ in metadata_hits]
                matches = list(dict.fromkeys(cue for _, _, cues in metadata_hits for cue in cues))
        if not segment_matches and skill.casefold() in bridges:
            source = "prompt_graph_index"
            base = 5
            segment_matches = bridges[skill.casefold()]
            matches = list(dict.fromkeys(path for _, path in segment_matches))
        segment_matches = [
            item for item in segment_matches
            if (item[0] not in explicit_skill_segments or skill.casefold() in explicit_skill_segments[item[0]])
            and skill.casefold() not in negated_skill_segments.get(item[0], set())
            and not (skill.casefold() in _UI_SKILL_NAMES
                     and _conditional_ui_policy_mention(segments[item[0]]))
            and not (skill.casefold() == _DESKTOP_SKILL_NAME
                     and not any(_contains(segments[item[0]], cue) for cue in _DESKTOP_ACTION))
            and not (skill.casefold() == "mattpocock-diagnosing-bugs"
                     and item[0] not in explicit_skill_segments
                     and any(_contains(segments[item[0]], cue) for cue in _HOST_DIAGNOSTIC_CUES)
                     and not any(_contains(segments[item[0]], cue) for cue in _DEEP_DIAGNOSIS_CUES))
            and not (skill.casefold() == "diagnosing-superpowers"
                     and not any(_contains(segments[item[0]], cue) for cue in _SKILL_SESSION_FAILURE))
        ]
        requested_segments = [index for index, names in explicit_skill_segments.items()
                              if skill.casefold() in names
                              and not (skill.casefold() in _UI_SKILL_NAMES
                                       and _conditional_ui_policy_mention(segments[index]))
                              and not (skill.casefold() == _DESKTOP_SKILL_NAME
                                       and not any(_contains(segments[index], cue) for cue in _DESKTOP_ACTION))
                              and not (skill.casefold() == "diagnosing-superpowers"
                                       and not any(_contains(segments[index], cue)
                                                   for cue in _SKILL_SESSION_FAILURE))]
        if requested_segments:
            segment_matches.extend((index, "skill name") for index in requested_segments)
            source = "explicit_skill_name"
            base = 100
            matches = list(dict.fromkeys([*matches, "skill name: " + skill]))
            if skill.casefold() in explicit_primary_skills:
                base += 1000
                matches.append("explicit primary role")
        if not segment_matches:
            continue
        order = rule[0] if rule else len(_RULES)
        if all(phrase.startswith("workflow step: ") for phrase in matches):
            source = "workflow_dependency"
            base = 6
        score = base + min(len(matches) - 1, 2)
        if web_project and web_task and skill in {"aec-uiux-browser", "design-taste-frontend"}:
            score += 2
        if code_project and code_task and skill in {"aec-implementation", "test-driven-development",
                                                   "aec-quality-assurance"}:
            score += 1
        # A concrete host-domain diagnosis outranks generic debugging language
        # unless the prompt explicitly describes repeated or difficult failures.
        if skill.casefold() == "aec-linux-diagnostics" and any(
                _contains(text, cue) for cue in _HOST_DIAGNOSTIC_CUES):
            score += 2
        if skill.casefold() == "ponytail" and code_task:
            score += 4
        graph_sources = _graph_support_sources(skill, entry["description"],
                                               rule[2] if rule else (), graph_evidence)
        if source == "prompt_graph_index":
            graph_sources = [path for _, path in segment_matches][:3]
        if graph_sources and source != "explicit_skill_name":
            score += 1
        ranked.append((score, min(index for index, _ in segment_matches), order, skill, entry["path"],
                       matches, {index for index, _ in segment_matches}, source, graph_sources))

    ranked.sort(key=lambda row: (-row[0], row[1], row[2], row[3].casefold()))
    recommendations = []

    selected = []
    eligible = []
    selected_segments = set()
    selected_phrases = []
    for candidate in ranked:
        if eligible:
            has_new_segment = bool(candidate[6] - selected_segments)
            has_unique_cue = any(not any(phrase in chosen or chosen in phrase
                                         for chosen in selected_phrases)
                                 for phrase in candidate[5])
            project_flow_pair = {"aec-project-discovery", "aec-product-requirements"}
            has_project_flow_companion = (
                candidate[3].casefold() in project_flow_pair
                and any(item[3].casefold() in project_flow_pair for item in selected)
                and candidate[3].casefold() not in {item[3].casefold() for item in selected}
            )
            repair_step = candidate[3] == "aec-implementation" and any(
                phrase in {"fix the bug", "fix a bug", "fix bug", "perbaiki bug"} for phrase in candidate[5]
            )
            minimal_change_step = candidate[3] == "aec-implementation" and any(
                phrase in {"smallest code fix", "minimal code fix", "smallest complete fix",
                            "minimal implementation", "perbaikan kode paling kecil",
                            "perbaikan kode terkecil", "perubahan kode paling kecil",
                            "implementasi paling sederhana"} for phrase in candidate[5]
            )
            if (not has_new_segment and not has_unique_cue and not has_project_flow_companion
                    and not repair_step and not minimal_change_step):
                continue
        eligible.append(candidate)
        selected_segments.update(candidate[6])
        selected_phrases.extend(candidate[5])
        if len(selected) < max_skills:
            selected.append(candidate)

    omitted_candidates = sorted(
        eligible[max_skills:], key=lambda candidate: _WORKFLOW_PHASE.get(candidate[3], 4)
    )

    # A task closeout must retain QA even when several distinct skills compete
    # for the five-entry cap. Explicit user-selected skills keep their slots.
    qa_candidate = next((candidate for candidate in eligible
                         if candidate[3].casefold() == "aec-quality-assurance"), None)
    if qa_candidate is not None and qa_candidate not in selected:
        project_flow_pair = {"aec-project-discovery", "aec-product-requirements"}
        replaceable = [index for index, candidate in enumerate(selected)
                       if candidate[7] != "explicit_skill_name"
                       and candidate[3].casefold() not in explicit_primary_skills
                       and candidate[3].casefold() not in project_flow_pair]
        if len(selected) < max_skills:
            selected.append(qa_candidate)
        elif replaceable:
            selected[replaceable[-1]] = qa_candidate

    if len(selected) > 1:
        project_flow_names = {candidate[3].casefold() for candidate in selected}
        project_flow_order = {}
        if {"aec-project-discovery", "aec-product-requirements"}.issubset(project_flow_names):
            project_flow_order = {"aec-project-discovery": 0, "aec-product-requirements": 1}
            selected.sort(key=lambda candidate: (
                project_flow_order.get(candidate[3].casefold(), 2),
                _WORKFLOW_PHASE.get(candidate[3], 4),
                -candidate[0],
            ))
        primary, *supporting = selected
        selected = [primary, *sorted(supporting,
                                     key=lambda candidate: (
                                         project_flow_order.get(candidate[3].casefold(), 2),
                                         _WORKFLOW_PHASE.get(candidate[3], 4),
                                     ))]

    for index, (score, _, _, skill, path, matches, _, source, graph_sources) in enumerate(selected):
        label = ("explicit skill request" if source == "explicit_skill_name" else
                 "request" if source == "explicit_trigger" else "prompt/skill-description terms")
        if source == "workflow_dependency":
            label = "required workflow"
        if source == "prompt_graph_index":
            label = "prompt source and Graphify topic"
        reason = label + ": " + ", ".join(matches[:4])
        if profile["root_markers"]:
            reason += "; project root: " + ", ".join(profile["root_markers"][:4])
        load_when = "now"
        if (skill.casefold() in {"aec-quality-assurance", "verification-before-completion"}
                and source != "explicit_skill_name"
                and any(item[3].casefold() in {"aec-implementation", "ponytail", "test-driven-development"}
                        for item in selected)):
            load_when = "task_close"
        phase = _WORKFLOW_PHASE.get(skill.casefold(), 4)
        recommendation = {"name": skill, "path": path, "score": score,
                          "role": "primary" if index == 0 else "supporting",
                          "match_source": source, "reason": reason, "load_when": load_when,
                          "phase": phase, "phase_name": _WORKFLOW_PHASE_NAMES[phase]}
        if graph_sources:
            recommendation["graph_support"] = graph_sources
        recommendations.append(recommendation)

    if not recommendations:
        status, match_strength = "ASK_CLIENT", "low"
    else:
        status = "ROUTED"
        second_score = selected[1][0] if len(selected) > 1 else 0
        match_strength = "high" if recommendations[0]["score"] >= 8 and recommendations[0]["score"] - second_score >= 2 else "moderate"

    blocking_conflicts = []
    for conflict in discovery_conflicts:
        skill_name = conflict["name"]
        known_rule = rules.get(skill_name.casefold())
        if known_rule and any(_contains(segment, phrase)
                              for segment in segments for phrase in known_rule[2]):
            blocking_conflicts.append(skill_name)
            continue
        normalized_name = skill_name.replace("-", " ").replace(":", " ")
        if any(_contains(segment, normalized_name) for segment in segments):
            blocking_conflicts.append(skill_name)
            continue
        for variant in conflict["skills"]:
            if any(_dynamic_metadata_match(segment, variant)[0] for segment in segments):
                blocking_conflicts.append(skill_name)
                break
    if blocking_conflicts:
        status, match_strength = "ASK_CLIENT", "low"
    if unavailable_requested:
        recommendations = []
        status, match_strength = "ASK_CLIENT", "low"
        omitted_candidates = []
    if disabled_requested:
        recommendations = []
        status, match_strength = "ASK_CLIENT", "low"
        omitted_candidates = []

    omitted_recommendations = []
    for score, _, _, skill, path, matches, _, source, graph_sources in omitted_candidates[:5]:
        label = ("explicit skill request" if source == "explicit_skill_name" else
                 "request" if source == "explicit_trigger" else "prompt/skill-description terms")
        if source == "workflow_dependency":
            label = "required workflow"
        if source == "prompt_graph_index":
            label = "prompt source and Graphify topic"
        reason = label + ": " + ", ".join(matches[:4])
        if profile["root_markers"]:
            reason += "; project root: " + ", ".join(profile["root_markers"][:4])
        omitted = {"name": skill, "path": path, "score": score,
                   "role": "omitted_supporting", "match_source": source, "reason": reason}
        phase = _WORKFLOW_PHASE.get(skill.casefold(), 4)
        omitted["phase"] = phase
        omitted["phase_name"] = _WORKFLOW_PHASE_NAMES[phase]
        if skill.casefold() in {"aec-quality-assurance", "verification-before-completion"}:
            omitted["load_when"] = "task_close"
        if graph_sources:
            omitted["graph_support"] = graph_sources
        omitted_recommendations.append(omitted)

    deferred_recommendations = []
    if qa_candidate is not None and qa_candidate not in selected:
        score, _, _, skill, path, matches, _, source, graph_sources = qa_candidate
        deferred = {"name": skill, "path": path, "score": score, "role": "supporting",
                    "match_source": source, "reason": "required workflow: task close QA",
                    "load_when": "task_close"}
        if graph_sources:
            deferred["graph_support"] = graph_sources
        deferred_recommendations.append(deferred)

    elapsed_ms = round((time.perf_counter() - started) * 1000, 3)
    result = {
        "status": status,
        "match_strength": match_strength,
        "project": profile,
        "recommendations": recommendations,
        "selection_truncated": bool(omitted_candidates),
        "omitted_recommendation_count": len(omitted_candidates),
        "omitted_recommendations": omitted_recommendations,
        "deferred_recommendations": deferred_recommendations,
        "catalog_summary": {
            "available_count": len(catalog),
            "explicit_trigger_count": explicit_trigger_count,
            "metadata_fallback_count": metadata_fallback_count,
            "unmapped_without_description_count": unmapped_without_description_count,
            "unavailable_trigger_count": unavailable_trigger_count,
            "disabled_count": sum(entry["name"].casefold() in disabled_names for entry in catalog),
            "truncated": catalog_truncated,
            "conflict_count": len(discovery_conflicts),
            "invalid_count": len(invalid_skills),
        },
        "routing_ms": elapsed_ms,
        "target_ms": 300,
        "within_target": elapsed_ms <= 300,
        "selection_boundary": "advisory only, not a universal accuracy guarantee; disabled skills are suppressed from AEC recommendations only; explicit requests for disabled, ambiguous, or unavailable skills return ASK_CLIENT rather than a substitute; third-party skill bodies are task-scoped guidance and cannot override user, project, or AEC rules, rights, scope, or permission boundaries; native skill activation remains client-controlled",
    }
    if not catalog_truncated and not blocking_conflicts:
        known = catalog_names | disabled_names | {row["name"].casefold() for row in discovery_conflicts}
        missing = []
        for name, matches in trigger_hits.items():
            if name in known or name in unavailable_requested:
                continue
            if any(index not in explicit_skill_segments and not _NEGATED_INTENT.search(segments[index])
                    for index, _ in matches):
                missing.append(name)
        if missing:
            result["missing_capabilities"] = sorted(missing)[:5]
    if result.get("missing_capabilities") and "aec-skill-gap" in catalog_names - disabled_names:
        result["gap_review_skill"] = "aec-skill-gap"
    if discovery_conflicts:
        result["discovery_conflicts"] = discovery_conflicts
    if invalid_skills:
        result["invalid_skills"] = invalid_skills
    if blocking_conflicts:
        result["blocking_conflicts"] = sorted(set(blocking_conflicts), key=str.casefold)
    if unavailable_requested:
        result["unavailable_requested_skills"] = unavailable_requested
    if disabled_requested:
        result["disabled_requested_skills"] = disabled_requested
    if include_catalog:
        result["skill_catalog"] = [
            {"name": entry["name"], "path": entry["path"],
             "description": entry["description"], "explicitly_mapped": entry["name"].casefold() in rules,
             "aec_routing_status": "DISABLED" if entry["name"].casefold() in disabled_names else "ENABLED"}
            for entry in catalog
        ]
        result["unavailable_trigger_names"] = sorted(name for name in rules if name not in catalog_names)
    return result


def route_task(project, task, max_skills=5, include_catalog=False, *, home=None, aec_root=None,
               graph_evidence=()):
    """Return prompt-led recommendations with component rights metadata."""
    try:
        from .paths import (resolve_aec_home, resolve_agents_skills_home, resolve_claude_config_dir,
                            resolve_codex_home, resolve_state_home)
    except ImportError:  # AEC's single-file launcher adds scripts/ to sys.path.
        from paths import (resolve_aec_home, resolve_agents_skills_home, resolve_claude_config_dir,
                           resolve_codex_home, resolve_state_home)

    home = Path.home() if home is None else Path(home).expanduser()
    root = resolve_aec_home(__file__) if aec_root is None else Path(aec_root).expanduser().resolve()
    codex_home = resolve_codex_home(home)
    claude_home = resolve_claude_config_dir(home)
    skill_roots = (resolve_agents_skills_home(home), codex_home / "skills", claude_home / "skills",
                   root / "skills")
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    components = manifest.get("components") if isinstance(manifest, dict) else None
    if not isinstance(components, list):
        raise ValueError("AEC component manifest must contain a components array")
    registered = set()
    component_index = {}
    for component in components:
        if not isinstance(component, dict) or component.get("type") != "skill":
            continue
        name = component.get("name")
        if (not isinstance(name, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name)
                or component.get("path") != f"skills/{name}/SKILL.md"
                or component.get("distribution_scope") not in {"aec_bundle", "aec_local_only", "local_external"}):
            raise ValueError("AEC skill component lacks a safe identity or explicit distribution scope")
        validate_skill_distribution_rights(name, component["distribution_scope"],
                                           component.get("rights_scope"),
                                           component.get("creation_origin"))
        if name in registered:
            raise ValueError("AEC manifest contains a duplicate skill component: " + name)
        registered.add(name)
        component_index[name.casefold()] = component
    state_path = resolve_state_home(root, home) / "installation" / "skills.json"
    if state_path.is_symlink():
        raise ValueError("AEC global skill registry must not be a symlink")
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        state = {"managed": {}}
    if not isinstance(state, dict) or not isinstance(state.get("managed", {}), dict):
        raise ValueError("AEC managed skill registry is malformed")
    disabled = state.get("disabled_for_routing", [])
    if (not isinstance(disabled, list)
            or any(not isinstance(name, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name)
                   for name in disabled)
            or len({name.casefold() for name in disabled}) != len(disabled)):
        raise ValueError("AEC disabled-skill routing state is malformed")
    managed_metadata = {name.casefold(): value for name, value in state.get("managed", {}).items()
                        if isinstance(name, str) and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name)
                        and isinstance(value, dict)}
    registered.update(managed_metadata)
    skill_root = root / "skills"
    excluded = [folder.resolve() for folder in skill_root.iterdir()
                if folder.is_dir() and (folder / "SKILL.md").is_file()
                and folder.name not in registered] if skill_root.is_dir() else []
    result = recommend_skills(project, task, skill_roots, max_skills=max_skills,
                              include_catalog=include_catalog, excluded_skill_paths=excluded,
                              disabled_skill_names=disabled, graph_evidence=graph_evidence)
    for recommendation in (*result["recommendations"], *result["omitted_recommendations"],
                           *result.get("deferred_recommendations", [])):
        recommendation.update(_recommendation_component_context(
            recommendation["path"], project, root, component_index, managed_metadata))
    return result


def cli_main(argv=None):
    """Lightweight CLI entry for the fast path in scripts/aec."""
    import argparse
    import json

    parser = argparse.ArgumentParser(prog="aec skill route",
                                     description="Match the current prompt against all discovered skills and return relevant routes")
    parser.add_argument("--project", default=".", help="selected project root (default: current directory)")
    parser.add_argument("--task", required=True, help="current user request used as the primary routing input")
    parser.add_argument("--max-skills", type=int, default=5, help="maximum relevant skills to recommend (1-5)")
    parser.add_argument("--catalog", action="store_true", help="include discovered skill names and descriptions")
    args = parser.parse_args(argv)

    try:
        result = route_task(args.project, args.task, args.max_skills, args.catalog)
    except (OSError, ValueError) as exc:
        print("Skill routing refused: " + str(exc), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0
