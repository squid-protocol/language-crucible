import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

def audit_physical_disk(target_path):
    root = Path(target_path).resolve()

    total_files = 0
    ext_counts = defaultdict(int)

    # Explicitly blind the auditor to Git noise and your output telemetry
    IGNORED_DIRS = {'.git', 'raw output', 'tools', 'telemetry'}

    for dirpath, dirnames, filenames in os.walk(root):
        # In-place modification to instantly prune ignored directories from the walk
        dirnames[:] = [d for d in dirnames if d not in IGNORED_DIRS]

        for file in filenames:
            total_files += 1

            # Extract extension, grouping extensionless files explicitly
            ext = Path(file).suffix.lower()
            if not ext:
                ext = '<no_extension>'

            ext_counts[ext] += 1

    return total_files, ext_counts


# ---------------------------------------------------------------------------
# Provenance audit (squid-protocol/language-crucible issue #4)
#
# Walks every data/<language>/<repo> folder and tries to establish where it
# came from: a local LICENSE/COPYING file (if any), and a name-matched clone
# in the gitgalaxy/data full-repo pool (if the pool is present on this
# machine -- it won't be in CI, and that's fine, matching just gets skipped).
#
# This does NOT replace human review. Confidence levels exist precisely so
# nobody downstream mistakes an automated name-match for a verified fact:
#   - "exact"          verified by the person who copied the files in, against
#                       the specific pool commit they copied from. Hardcoded
#                       below for the repos this was true for -- there is no
#                       way to derive "exact" after the fact, only to record it
#                       honestly when it happens.
#   - "pool-reference"  a same-named directory was found in the pool, and its
#                       *current* HEAD commit is recorded, but nobody has
#                       verified that's the commit the data/ files actually
#                       came from (they may predate this tool, or the pool
#                       clone may have moved on since).
#   - "unknown"         no confident pool match and/or no local license file.
#                       Recorded as unknown deliberately -- per issue #4,
#                       an honest "unknown" beats an asserted-but-wrong guess.
# ---------------------------------------------------------------------------

DEFAULT_POOL_PATH = os.environ.get(
    "GITGALAXY_POOL_PATH", "/srv/storage_16tb/projects/gitgalaxy/data"
)

# Repos personally curated (2026-08-28, cobol/jcl/shell/powershell/lua/livecode
# passes) where the commit below is verified against the exact copy operation,
# not just a same-named pool directory found after the fact. Keep this in sync
# with the Commit columns in the corresponding data/<language>/SOURCES.md --
# this dict is the single source of truth those tables were written from.
EXACT_PROVENANCE = {
    ("cobol", "cics-genapp"): ("https://github.com/cicsdev/cics-genapp", "63eca1b670d9199637bdc2ca7df6e4189a58c892", "Eclipse Public License 2.0"),
    ("cobol", "cics-banking-sample-application-cbsa"): ("https://github.com/cicsdev/cics-banking-sample-application-cbsa", "46cbda52051d5cded017d72ad653df68b8ec1b60", "Eclipse Public License 2.0"),
    ("cobol", "CICS-Cobol"): ("https://github.com/mainframe-projects/CICS-Cobol", "3fd4d46cabc39079ab198c52c235e58ab017beb7", "GNU GPL v2.0"),
    ("cobol", "cobol-programming-course"): ("https://github.com/openmainframeproject/cobol-programming-course", "11aca51998e11181925ff16c20b32c220360ff66", "CC-BY-4.0"),
    ("cobol", "zopeneditor-sample"): ("https://github.com/IBM/zopeneditor-sample", "41f70551d85233829a90f7891af2b56092b471c3", "Apache License 2.0"),
    ("cobol", "cash-account-cobol"): ("https://github.com/IBMStockTrader/cash-account-cobol", "c35db0d1f283367109bcd5dfadd76560cf53b2dc", "Apache License 2.0"),
    ("cobol", "cobrix"): ("https://github.com/AbsaOSS/cobrix", "7200b77cdebb4244137f88b48e908acfc4ccbee1", "Apache License 2.0"),
    ("cobol", "gnucobol"): ("https://github.com/paulsmith/gnucobol", "d139d06201cf0aba9d143e0f675f446c19603b36", "GNU GPL v3.0"),
    ("cobol", "che-che4z-lsp-for-cobol"): ("https://github.com/eclipse-che4z/che-che4z-lsp-for-cobol", "dd1133952579575082914476fa699667b8790e1d", "Eclipse Public License 2.0"),
    # cobol 2x pass (2026-08-30). Same convention: curated subsets copied from
    # the pool clone at the commit below, at copy time -> exact.
    ("cobol", "che-che4z_nist_ccvs85"): ("https://github.com/eclipse-che4z/che-che4z-lsp-for-cobol", "dd1133952579575082914476fa699667b8790e1d", "Eclipse Public License 2.0"),
    ("cobol", "che-che4z_lsp_project_fixtures"): ("https://github.com/eclipse-che4z/che-che4z-lsp-for-cobol", "dd1133952579575082914476fa699667b8790e1d", "Eclipse Public License 2.0"),
    ("cobol", "cobol-check"): ("https://github.com/openmainframeproject/cobol-check", "e372dd7f436c471883bd58ac71aab49861a57e5d", "Apache License 2.0"),
    ("cobol", "cics-java-jcics-samples"): ("https://github.com/cicsdev/cics-java-jcics-samples", "11e86326f2600220cc610bdf4bee9afa77c206c0", "Apache License 2.0"),
    # CICS coverage gaps (2026-09-24, gitgalaxy#3495/#3512): web server/client
    # COBOL, copied from pool clones at the commit below -> exact.
    ("cobol", "zECS"): ("https://github.com/walmartlabs/zECS", "6d6bcbbc89c9be086a58cb7ad2ff4d702e873d02", "Apache License 2.0"),
    ("cobol", "Z-SMS-Gateway"): ("https://github.com/philhp/Z-SMS-Gateway", "37fe29d4802817791357c026b7713edb30e01afc", "Apache License 2.0"),
    ("jcl", "cics-java-jcics-samples"): ("https://github.com/cicsdev/cics-java-jcics-samples", "11e86326f2600220cc610bdf4bee9afa77c206c0", "Apache License 2.0"),
    ("jcl", "cics-genapp"): ("https://github.com/cicsdev/cics-genapp", "63eca1b670d9199637bdc2ca7df6e4189a58c892", "Eclipse Public License 2.0"),
    ("jcl", "cics-banking-sample-application-cbsa"): ("https://github.com/cicsdev/cics-banking-sample-application-cbsa", "46cbda52051d5cded017d72ad653df68b8ec1b60", "Eclipse Public License 2.0"),
    ("jcl", "cobol-programming-course"): ("https://github.com/openmainframeproject/cobol-programming-course", "11aca51998e11181925ff16c20b32c220360ff66", "CC-BY-4.0"),
    ("jcl", "zopeneditor-sample"): ("https://github.com/IBM/zopeneditor-sample", "41f70551d85233829a90f7891af2b56092b471c3", "Apache License 2.0"),
    ("jcl", "cash-account-cobol"): ("https://github.com/IBMStockTrader/cash-account-cobol", "c35db0d1f283367109bcd5dfadd76560cf53b2dc", "Apache License 2.0"),
    ("shell", "kubernetes"): ("https://github.com/kubernetes/kubernetes", "da663405beb487d66c27a0220ea4073305ae9077", "Apache License 2.0"),
    ("shell", "freebsd-src"): ("https://github.com/freebsd/freebsd-src", "c70755bc0d8f703dbaa1520c15e8213a95847dd5", "BSD (multiple clauses)"),
    ("shell", "linux"): ("https://github.com/torvalds/linux", "3aae9383f42f687221c011d7ee87529398e826b3", "GNU GPL v2.0"),
    ("shell", "serenity"): ("https://github.com/SerenityOS/serenity", "c224a9b0d6c1ae4868d2b34f0bdc7e7c2cd9e1c9", "BSD 2-Clause License"),
    ("shell", "illumos-gate"): ("https://github.com/illumos/illumos-gate", "bb22c2af5c5ffa416f82a7b13a92d58240c65a83", "CDDL-1.0"),
    ("shell", "haiku"): ("https://github.com/haiku/haiku", "040fad1a4ab88eae509a1e098fe373b3041a03cf", "MIT License"),
    ("shell", "darwin-xnu"): ("https://github.com/apple/darwin-xnu", "2ff845c2e033bd0ff64b5b6aa6063a1f8f65aa32", "Apple Public Source License 2.0"),
    ("shell", "reactos"): ("https://github.com/reactos/reactos", "1ae75e00ae1e785aa8b89ef56afab36b3ad9d27c", "GNU GPL v2.0"),
    ("shell", "curl"): ("https://github.com/curl/curl", "8f3f470baec57f5e53e11fc2ecaa749201ca9c0c", "curl license"),
    ("shell", "ansible"): ("https://github.com/ansible/ansible", "8d24f0d32ffbc135cd1890c494ffa6730b994c8f", "GNU GPL v3.0"),
    ("shell", "moby"): ("https://github.com/moby/moby", "d74daf1afe932c3579fc98ffc8f4378e5357c2a0", "Apache License 2.0"),
    ("shell", "sqlite"): ("https://github.com/sqlite/sqlite", "f270460366134e350ad6e1509957f812c9700d2b", "Public Domain"),
    ("shell", "brew"): ("https://github.com/Homebrew/brew", "ff29aa966b3127a32e5637bde7d5c0195186d6d4", "BSD 2-Clause License"),
    ("powershell", "core"): ("https://github.com/PowerShell/PowerShell", "a17f1761eca57d90856062e35add0f013a1c703f", "MIT License"),
    ("powershell", "PowerToys"): ("https://github.com/microsoft/PowerToys", "4ce451edd0a66ba4fe1366ff6a912c30be59feb3", "MIT License"),
    ("powershell", "roslyn"): ("https://github.com/dotnet/roslyn", "849bed61024b171e673b9a1fac565b30e3ae1934", "MIT License"),
    ("powershell", "runtime"): ("https://github.com/dotnet/runtime", "aba46e33ea5ddd45d90e5c6a8b46bba6744ddc9a", "MIT License"),
    ("powershell", "nvda"): ("https://github.com/nvaccess/nvda", "a94c7f85bd2e8e3e290b314244ea921c4cd01b4c", "GNU GPL v2.0"),
    ("lua", "redis"): ("https://github.com/redis/redis", "2ba0194fbe5820cab8602bfa633a7d27e97cabdd", "MIT License (vendored)"),
    ("lua", "cosmopolitan"): ("https://github.com/jart/cosmopolitan", "eedf7d2db6e5ee0e228862690339c166a3f003a7", "ISC License"),
    ("lua", "pandoc"): ("https://github.com/jgm/pandoc", "7777de6adb166d92b4c9ee4b24054637ab8477b7", "GNU GPL v2.0-or-later"),
    ("lua", "freebsd-src"): ("https://github.com/freebsd/freebsd-src", "c70755bc0d8f703dbaa1520c15e8213a95847dd5", "BSD (multiple clauses)"),
    ("lua", "darwin-xnu"): ("https://github.com/apple/darwin-xnu", "2ff845c2e033bd0ff64b5b6aa6063a1f8f65aa32", "Apple Public Source License 2.0"),
    ("livecode", "livecode"): ("https://github.com/livecode/livecode", "4606a10ea10b16d5071d0f9f263ccdd7ede8b31d", "GNU GPL v3.0 (with ATL/OpenSSL exception)"),
    # html / css expansion (2026-08-30). Each folder is a curated subset copied
    # from the same-named clone in the gitgalaxy/data pool at the commit below --
    # recorded exact because this is the copy operation, not a later name-match.
    ("html", "threejs_shader_examples"): ("https://github.com/mrdoob/three.js", "f04b082d40e8104ea3003c13fdf9dd6db8f88971", "MIT License"),
    ("html", "revealjs_decks"): ("https://github.com/hakimel/reveal.js", "8bbbcf83104b817f5882a0e04772b9f9e26b265b", "MIT License"),
    ("html", "html5_boilerplate"): ("https://github.com/h5bp/html5-boilerplate", "ce8ad3c32e1744da4adecb978797168d5ee7df51", "MIT License"),
    ("html", "jquery_test_fixtures"): ("https://github.com/jquery/jquery", "b43c8046f5196186fcba0860dae1680f42797f93", "MIT License"),
    ("html", "vscode_webviews"): ("https://github.com/microsoft/vscode", "a8d7dcd8683eef847562052b722d477b5134ef76", "MIT License"),
    ("html", "angular_adev_templates"): ("https://github.com/angular/angular", "9d76ac82290e047f1481fb38bd95233e951a77de", "MIT License"),
    ("html", "playwright_dom_fixtures"): ("https://github.com/microsoft/playwright", "ff6d41b3cb7bbf31f8d5b75793fec38c0151ca44", "Apache License 2.0"),
    ("html", "cesium_sandcastle"): ("https://github.com/CesiumGS/cesium", "0becdbfc17b1015c338e147103876e2ac049f91e", "Apache License 2.0"),
    ("css", "bootstrap_dist"): ("https://github.com/twbs/bootstrap", "060ff24924a2be67feb309b121b32559a549d02c", "MIT License"),
    ("css", "bootstrap_minified"): ("https://github.com/twbs/bootstrap", "060ff24924a2be67feb309b121b32559a549d02c", "MIT License"),
    ("css", "tailwindcss_atrules"): ("https://github.com/tailwindlabs/tailwindcss", "d7fc281a0e678bf92f0e82f4ab1b8edfd7cb1675", "MIT License"),
    ("css", "mediawiki_resources"): ("https://github.com/wikimedia/mediawiki", "8863834e673e4f297bfbc40cd4d54ee9027ad876", "GNU GPL v2.0"),
    ("css", "threejs_app_ui"): ("https://github.com/mrdoob/three.js", "f04b082d40e8104ea3003c13fdf9dd6db8f88971", "MIT License"),
    ("css", "gutenberg_css_modules"): ("https://github.com/WordPress/gutenberg", "4af0efd09488abc25e84933c634230ac884cc2f8", "GNU GPL v2.0"),
    ("css", "cytoscape_docs"): ("https://github.com/cytoscape/cytoscape.js", "816e98077a6447f491efec81b22cab19e5a56f25", "MIT License"),
    ("css", "revealjs_themes"): ("https://github.com/hakimel/reveal.js", "8bbbcf83104b817f5882a0e04772b9f9e26b265b", "MIT License"),
    # groovy expansion (2026-08-30). Curated subsets copied from the pool clone
    # at the commit below, at copy time -> exact. (The pre-existing `gradle` and
    # `spock` folders hold only .java and stay pool-reference.)
    ("groovy", "gradle_dsl_snippets"): ("https://github.com/gradle/gradle", "db62c2f2b404217cb6a7eef2598c6e84ab08fa27", "Apache License 2.0"),
    ("groovy", "gradle_buildlogic_groovy"): ("https://github.com/gradle/gradle", "db62c2f2b404217cb6a7eef2598c6e84ab08fa27", "Apache License 2.0"),
    ("groovy", "gradle_integtest_specs"): ("https://github.com/gradle/gradle", "db62c2f2b404217cb6a7eef2598c6e84ab08fa27", "Apache License 2.0"),
    ("groovy", "gradle_sample_task_classes"): ("https://github.com/gradle/gradle", "db62c2f2b404217cb6a7eef2598c6e84ab08fa27", "Apache License 2.0"),
    ("groovy", "spock_specs"): ("https://github.com/spockframework/spock", "b71e3d7590dae28d608aa92f90b45bef33aaeda8", "Apache License 2.0"),
    ("groovy", "spock_core_groovy"): ("https://github.com/spockframework/spock", "b71e3d7590dae28d608aa92f90b45bef33aaeda8", "Apache License 2.0"),
    ("groovy", "spock_smoke_specs"): ("https://github.com/spockframework/spock", "b71e3d7590dae28d608aa92f90b45bef33aaeda8", "Apache License 2.0"),
    ("groovy", "spring_boot_gradle"): ("https://github.com/spring-projects/spring-boot", "5cecd3922fce651f13d16a85d8a29efaa7f44cfd", "Apache License 2.0"),
    ("groovy", "flutter_android_gradle"): ("https://github.com/flutter/flutter", "75910740753c13a858bb39c3686afb71675e8dc4", "BSD 3-Clause License"),
    ("groovy", "kotlin_build_gradle"): ("https://github.com/JetBrains/kotlin", "bcdc78880f23dd07f10607332e8a89a5e72d4e9a", "Apache License 2.0"),
    ("groovy", "godot_android_gradle"): ("https://github.com/godotengine/godot", "4a919adccf8e398aceca75399c539078c54fe97f", "MIT License"),
    ("groovy", "retrofit_gradle"): ("https://github.com/square/retrofit", "77e6ba21d9ba372d1b23ef29881912910da23347", "Apache License 2.0"),
    ("groovy", "jenkins_view_groovy"): ("https://github.com/jenkinsci/jenkins", "bc6a2222ce5a9e104a4f5a96653f0e879461936b", "MIT License"),
    ("groovy", "fineract_gradle_plugin"): ("https://github.com/apache/fineract", "e6e5a4b6eec5a33d327546c640e6b7f281b5ae42", "Apache License 2.0"),
    # assembly / sqlite / tcl expansion (2026-08-30). Same rule: curated subset
    # copied from the pool clone at the commit below, at copy time -> exact.
    ("assembly", "nasm_testsuite"): ("https://github.com/netwide-assembler/nasm", "3cb6231581679a9ab1a8eeb0342375eb7002cebe", "BSD 2-Clause License"),
    ("assembly", "cosmopolitan_syscalls"): ("https://github.com/jart/cosmopolitan", "eedf7d2db6e5ee0e228862690339c166a3f003a7", "ISC License"),
    ("assembly", "cosmopolitan_runtime"): ("https://github.com/jart/cosmopolitan", "eedf7d2db6e5ee0e228862690339c166a3f003a7", "ISC License"),
    ("assembly", "xv6_x86_kernel"): ("https://github.com/mit-pdos/xv6-public", "eeb7b415dbcb12cc362d0783e41c3d1f44066b17", "MIT License"),
    ("assembly", "freebsd_libc_string"): ("https://github.com/freebsd/freebsd-src", "c70755bc0d8f703dbaa1520c15e8213a95847dd5", "BSD (multiple clauses)"),
    ("assembly", "freebsd_kernel_arch"): ("https://github.com/freebsd/freebsd-src", "c70755bc0d8f703dbaa1520c15e8213a95847dd5", "BSD (multiple clauses)"),
    ("assembly", "linux_1_0_kernel"): ("https://github.com/kalamangga-net/linux-1.0", "733a0282d6e855c5eee87c86733dca8c0f3e1a42", "GNU GPL v2.0"),
    ("assembly", "hellosilicon_aarch64"): ("https://github.com/below/HelloSilicon", "29170b7e69970e8bfb74e5f210bfe20fa2229d8a", "MIT License"),
    ("assembly", "cpm65_6502"): ("https://github.com/davidgiven/cpm65", "ff7f5f938607195c562e53f0a4558086aab4663a", "BSD 2-Clause License"),
    ("assembly", "os_tutorial_x86"): ("https://github.com/cfenollosa/os-tutorial", "8002382ee56f876119f77217220b8a5034e9bac1", "BSD 3-Clause License"),
    ("assembly", "x86_bare_metal"): ("https://github.com/cirosantilli/x86-bare-metal-examples", "528ab2becc4992218ca0b7e297f3e1f1674268de", "GNU GPL v3.0"),
    # Replacement for the unlicensed raspberrypi_baremetal (2026-09-30): same
    # ARMv7/ARMv8 bare-metal coverage, MIT-licensed. Copied at the commit below.
    ("assembly", "rpi_smartstart_baremetal"): ("https://github.com/LdB-ECM/Raspberry-Pi", "33b176202b5ee12e19ed8757526190e62efb2975", "MIT License"),
    ("assembly", "blst_generated_asm"): ("https://github.com/supranational/blst", "f62244ef50ad1a603decdb8f215e982d2a467bb6", "Apache License 2.0"),
    ("sqlite", "sqlite_cli_scripts"): ("https://github.com/sqlite/sqlite", "f270460366134e350ad6e1509957f812c9700d2b", "Public Domain"),
    ("sqlite", "mediawiki_sqlite_tables"): ("https://github.com/wikimedia/mediawiki", "8863834e673e4f297bfbc40cd4d54ee9027ad876", "GNU GPL v2.0"),
    ("sqlite", "mediawiki_sqlite_alterpatches"): ("https://github.com/wikimedia/mediawiki", "8863834e673e4f297bfbc40cd4d54ee9027ad876", "GNU GPL v2.0"),
    ("sqlite", "sqitch_sqlite_engine"): ("https://github.com/sqitchers/sqitch", "0ab857e3bb5060e6feda0dd3e05ebb04f7aac85b", "MIT License"),
    ("sqlite", "prisma_sqlite_migrations"): ("https://github.com/prisma/prisma", "ada077ba32b5801d00d32f1434a45aaae7bc09a9", "Apache License 2.0"),
    ("sqlite", "prisma_typed_sql"): ("https://github.com/prisma/prisma", "ada077ba32b5801d00d32f1434a45aaae7bc09a9", "Apache License 2.0"),
    ("sqlite", "yii2_sqlite_schema"): ("https://github.com/yiisoft/yii2", "9265980e089733f657609a37a95ab86176cb6c00", "BSD 3-Clause License"),
    ("sqlite", "dancer2_sqlite"): ("https://github.com/PerlDancer/Dancer2", "25176c5b860493b4a6dcda5bc12ecbefa67df716", "Perl 5 terms (Artistic-1.0-or-GPL-1.0-or-later)"),
    ("sqlite", "flask_tutorial_sqlite"): ("https://github.com/pallets/flask", "7ef2946fb5151b745df30201b8c27790cac53875", "BSD 3-Clause License"),
    ("tcl", "sqlite_core_dml"): ("https://github.com/sqlite/sqlite", "f270460366134e350ad6e1509957f812c9700d2b", "Public Domain"),
    ("tcl", "sqlite_query_planner"): ("https://github.com/sqlite/sqlite", "f270460366134e350ad6e1509957f812c9700d2b", "Public Domain"),
    ("tcl", "sqlite_cte_window"): ("https://github.com/sqlite/sqlite", "f270460366134e350ad6e1509957f812c9700d2b", "Public Domain"),
    ("tcl", "sqlite_json_triggers"): ("https://github.com/sqlite/sqlite", "f270460366134e350ad6e1509957f812c9700d2b", "Public Domain"),
    ("tcl", "sqlite_fts5"): ("https://github.com/sqlite/sqlite", "f270460366134e350ad6e1509957f812c9700d2b", "Public Domain"),
    ("tcl", "sqlite_rtree"): ("https://github.com/sqlite/sqlite", "f270460366134e350ad6e1509957f812c9700d2b", "Public Domain"),
    ("tcl", "macports_port_api"): ("https://github.com/macports/macports-base", "81fb1d2acda818f1075dd2196b650466dbd35117", "BSD 3-Clause License"),
    ("tcl", "macports_registry"): ("https://github.com/macports/macports-base", "81fb1d2acda818f1075dd2196b650466dbd35117", "BSD 3-Clause License"),
    # yaml expansion (2026-09-03, issues #23/#24). Same rule: curated subsets
    # copied from the pool clone at the commit below, at copy time -> exact.
    ("yaml", "moby_workflows"): ("https://github.com/moby/moby", "d74daf1afe932c3579fc98ffc8f4378e5357c2a0", "Apache License 2.0"),
    ("yaml", "vscode_workflows"): ("https://github.com/microsoft/vscode", "23c0b41d69d42b85e1ae7ee4b99801dc4e21e232", "MIT License"),
    ("yaml", "serenity_composite_actions"): ("https://github.com/SerenityOS/serenity", "c224a9b0d6c1ae4868d2b34f0bdc7e7c2cd9e1c9", "BSD 2-Clause License"),
    ("yaml", "black_action"): ("https://github.com/psf/black", "e079b7e100d1e181d4ee860ee4512bf3326f32c3", "MIT License"),
    ("yaml", "grafana_compose"): ("https://github.com/grafana/grafana", "d9c23be0842c8ffd27e9dd7e7b6c78f0ea2a916b", "GNU AGPL v3.0"),
    ("yaml", "sqlmap_openapi"): ("https://github.com/sqlmapproject/sqlmap", "c310c695a100268f8b91613c33e0541a6e5cda17", "GNU GPL v2.0"),
    # Security-signal coverage (2026-10-02, gitgalaxy#4108): real upstream files
    # that make the golden master exercise signals that read 0 on the corpus
    # (unicode tag runs, worm pattern, bitwise crypto math, safety bypasses,
    # hardware bridge, ...). Copied from the pool clone at the commit below.
    ("javascript", "node_tls_security_tests"): ("https://github.com/nodejs/node", "cc967413c9b32e4d34d74a3b758ca71bee7a7746", "MIT"),
    ("javascript", "react_error_codes"): ("https://github.com/facebook/react", "74568e8627aa43469b74f2972f427a209639d0b6", "MIT"),
    ("javascript", "javascript_algorithms_bits"): ("https://github.com/trekhleb/javascript-algorithms", "115e42816808484f76de4e6703caa8280e03ed54", "MIT"),
    ("javascript", "cesium_particle_emitters"): ("https://github.com/CesiumGS/cesium", "0becdbfc17b1015c338e147103876e2ac049f91e", "Apache-2.0"),
    ("typescript", "excalidraw_text_wrapping"): ("https://github.com/excalidraw/excalidraw", "e18c1dd213000dde0ae94ef7eb00aab537b39708", "MIT"),
    ("typescript", "angular_zonejs_mocha"): ("https://github.com/angular/angular", "9d76ac82290e047f1481fb38bd95233e951a77de", "MIT"),
    ("typescript", "pixijs_examples"): ("https://github.com/pixijs/pixijs", "627a356cf297c027019195a7a27f1bf4b46c4767", "MIT"),
    ("python", "micropython_usb_tls"): ("https://github.com/micropython/micropython", "2dc2e30d98ee225070e990586526f8e43b3c95a2", "MIT"),
    ("python", "homeassistant_ble_integrations"): ("https://github.com/home-assistant/core", "375bd55ae6ea27814de1eaaf7c66846c4e767dc5", "Apache-2.0"),
    ("python", "django_db_tests"): ("https://github.com/django/django", "6b90f8a8d6994dc62cd91dde911fe56ec3389494", "BSD-3-Clause"),
    ("python", "pip_vendored_requests"): ("https://github.com/pypa/pip", "fc9550be97a09d3752b7ee77791418f17c27bb6e", "MIT"),
    ("python", "airflow_opsgenie_tests"): ("https://github.com/apache/airflow", "f391942b90f2347272c321bcdd092c7b109cdc9e", "Apache-2.0"),
    ("rust", "bevy_asset_examples"): ("https://github.com/bevyengine/bevy", "842fa5c4559303edbd1774013bc0f3d0dd529799", "MIT OR Apache-2.0"),
    ("rust", "tokio_util_rand"): ("https://github.com/tokio-rs/tokio", "ee4de818065a97c0be0d6bfc18fb36725349aef8", "MIT"),
    ("c", "freebsd_openpam"): ("https://github.com/freebsd/freebsd-src", "c70755bc0d8f703dbaa1520c15e8213a95847dd5", "BSD-3-Clause"),
    ("c", "cosmopolitan_intrin"): ("https://github.com/jart/cosmopolitan", "eedf7d2db6e5ee0e228862690339c166a3f003a7", "ISC"),
    ("cpp", "serenity_ak_siphash_cpu"): ("https://github.com/SerenityOS/serenity", "c224a9b0d6c1ae4868d2b34f0bdc7e7c2cd9e1c9", "BSD-2-Clause"),
    ("go", "kubernetes_kubectl_tls"): ("https://github.com/kubernetes/kubernetes", "da663405beb487d66c27a0220ea4073305ae9077", "Apache-2.0"),
    ("go", "go_runtime_rand"): ("https://github.com/golang/go", "d247ed00e498e9717fb7c80d126bee5a8afdb4e8", "BSD-3-Clause"),
    ("java", "flutter_android_editing_tests"): ("https://github.com/flutter/flutter", "75910740753c13a858bb39c3686afb71675e8dc4", "BSD-3-Clause"),
    ("java", "selenium_grid_session_queue"): ("https://github.com/SeleniumHQ/selenium", "549261ba1cccb1d3bfa662d35d7b144607abf51c", "Apache-2.0"),
    ("java", "jenkins_cli"): ("https://github.com/jenkinsci/jenkins", "bc6a2222ce5a9e104a4f5a96653f0e879461936b", "MIT"),
    ("php", "symfony_emoji_data"): ("https://github.com/symfony/symfony", "d75aa6cb9200149510699b90cb57e6e9be1408f9", "MIT"),
    ("php", "laravel_validation_rules"): ("https://github.com/laravel/framework", "6e6ec058bd555cd70b33656bd7254f3667b73822", "MIT"),
    ("ruby", "rails_http_token_auth"): ("https://github.com/rails/rails", "afd103d69abb7441da3d2ac5c737f8de3e678779", "MIT"),
    ("perl", "ack3_tests"): ("https://github.com/beyondgrep/ack3", "1c9cfd3508dd1109815d85e64c55656b00454289", "Artistic-2.0"),
    ("shell", "freebsd_sysbuild"): ("https://github.com/freebsd/freebsd-src", "c70755bc0d8f703dbaa1520c15e8213a95847dd5", "BSD-2-Clause"),
    ("zig", "zig_std_linux_mips"): ("https://github.com/ziglang/zig", "738d2be9d6b6ef3ff3559130c05159ef53336224", "MIT"),
    # AI/ML + diagram signal coverage (2026-10-02, gitgalaxy#4108): copied from pool
    # clones (langchain: PyPI sdist, blob-verified against the upstream tag) -> exact.
    ("python", "airflow_ai_providers"): ("https://github.com/apache/airflow", "f391942b90f2347272c321bcdd092c7b109cdc9e", "Apache License 2.0"),
    ("python", "homeassistant_anthropic"): ("https://github.com/home-assistant/core", "375bd55ae6ea27814de1eaaf7c66846c4e767dc5", "Apache License 2.0"),
    ("python", "langchain_agents"): ("https://github.com/langchain-ai/langchain", "dd637313c92db239433f792f6bdb4f14478eaa4d", "MIT License"),
    ("python", "tensorflow_ml_ops"): ("https://github.com/tensorflow/tensorflow", "c21c40c048e9b35d032d31ce41809c2cadeb8fca", "Apache License 2.0"),
    ("python", "tensorflow_model_fixtures"): ("https://github.com/tensorflow/tensorflow", "c21c40c048e9b35d032d31ce41809c2cadeb8fca", "Apache License 2.0"),
    ("python", "opencv_dnn_conversion"): ("https://github.com/opencv/opencv", "69bdcc93861cda196df935dd2975e6f1384ceced", "Apache License 2.0"),
    ("python", "thealgorithms_machine_learning"): ("https://github.com/TheAlgorithms/Python", "840ca00ad389a947205a4a928171499f2228cbb7", "MIT License"),
    ("python", "scikit-learn_examples"): ("https://github.com/scikit-learn/scikit-learn", "94af1dff678e8a7a6fc627b85a5489980c063331", "BSD 3-Clause License"),
    ("typescript", "nx_util_ai"): ("https://github.com/nrwl/nx", "557c876e96c1f92f39eb05cb79f0cf06973ee214", "MIT License"),
    ("typescript", "effect_ai_anthropic"): ("https://github.com/Effect-TS/effect", "70ce155cd73a3b4cd723fe955454b5837b428f76", "MIT License"),
    ("typescript", "excalibur_math"): ("https://github.com/excaliburjs/Excalibur", "3aa48c717952d2a01339eee72acc8036d087137a", "BSD 2-Clause License"),
    ("markdown", "airflow_job_lifecycle"): ("https://github.com/apache/airflow", "f391942b90f2347272c321bcdd092c7b109cdc9e", "Apache License 2.0"),
    ("markdown", "kubernetes_client_go"): ("https://github.com/kubernetes/kubernetes", "da663405beb487d66c27a0220ea4073305ae9077", "Apache License 2.0"),
    # 2026-11-23: gap languages the tree-sitter accuracy audit could not measure (no crucible data). Permissive upstreams only
    # (MIT, Apache-2.0, ISC, PostgreSQL); licenses read from each upstream's own LICENSE file; clones are shallow, so the commit is the pool HEAD.
    ("crystal", "kemal_framework"): ("https://github.com/kemalcr/kemal", "da9841225d8e7968763668ac8e8dd218cfdb1882", "MIT License"),
    ("crystal", "crystal_stdlib_http"): ("https://github.com/crystal-lang/crystal", "48118b0e8f564567495228e273ef6a88d563d15f", "Apache License 2.0"),
    ("elixir", "phoenix_framework"): ("https://github.com/phoenixframework/phoenix", "25ad987fe48f87bcb4f1f772ccfc8e9cacc423d2", "MIT License"),
    ("elixir", "elixir_stdlib"): ("https://github.com/elixir-lang/elixir", "4be04f7bf70002b1d13bd31fefebbd43dea5fdbf", "Apache License 2.0"),
    ("elixir", "elixir_tests"): ("https://github.com/elixir-lang/elixir", "4be04f7bf70002b1d13bd31fefebbd43dea5fdbf", "Apache License 2.0"),
    ("erlang", "cowboy_http_server"): ("https://github.com/ninenines/cowboy", "931f4ffcd35edb862405a67142c15042b0a51ca2", "ISC License"),
    ("erlang", "ranch_socket_pool"): ("https://github.com/ninenines/ranch", "4c42ff16d3f51df63585607f3f2bc8b5f406aa77", "ISC License"),
    ("fsharp", "giraffe_web"): ("https://github.com/giraffe-fsharp/Giraffe", "41d056027cba1b889732fa1e3ccd84a0b9dd6313", "Apache License 2.0"),
    ("hcl", "terraform_aws_vpc"): ("https://github.com/terraform-aws-modules/terraform-aws-vpc", "577ad620abe00da27a3a0f1e5acee041959fb3be", "Apache License 2.0"),
    ("julia", "dataframes_jl"): ("https://github.com/JuliaData/DataFrames.jl", "f995e957e0b999693ddae529f55fb019010dcf38", "MIT License"),
    ("nim", "nim_stdlib"): ("https://github.com/nim-lang/Nim", "a109d698f08127422c6a65cfc6eb85a8c963ab2a", "MIT License"),
    ("ocaml", "janestreet_base"): ("https://github.com/janestreet/base", "49a861eb32041978d72e369f85f89a4547a50f1f", "MIT License"),
    ("r", "dplyr_package"): ("https://github.com/tidyverse/dplyr", "819c99f7284b3a413b391c60bea49ae7bfb8bafc", "MIT License"),
    ("r", "rlang_package"): ("https://github.com/r-lib/rlang", "b4a2a057ea67613cc13cdbaed9eb0c421400e96a", "MIT License"),
    ("postgresql", "pgvector_extension"): ("https://github.com/pgvector/pgvector", "305e756a31e467fb5741ec997882c0f623300dce", "PostgreSQL License"),
    ("postgresql", "pgvector_tests"): ("https://github.com/pgvector/pgvector", "305e756a31e467fb5741ec997882c0f623300dce", "PostgreSQL License"),
    # 2026-11-25 (batch 4, pool expansion): haskell / solidity / fortran / swift were capped at one pool repo each, so new permissive upstreams were
    # shallow-cloned into the pool (HEAD at clone time) and evenly sampled.
    ("haskell", "xmonad_core"): ("https://github.com/xmonad/xmonad", "1ed7242e2b05dc1a5e2c88e7ef130288680e89c3", "BSD License"),
    ("haskell", "aeson_core"): ("https://github.com/haskell/aeson", "aafea1f4c2d4dfb5a0f068fab50bf8254256f25f", "BSD License"),
    ("solidity", "solady_utils"): ("https://github.com/Vectorized/solady", "258f67cc71e39cff307b726939ade17e9d8bcf5c", "MIT License"),
    ("fortran", "stdlib_fortran"): ("https://github.com/fortran-lang/stdlib", "7a87e3e23f44fb9ec3b4532d22c2c101950e4a6b", "MIT License"),
    ("fortran", "fpm_fortran"): ("https://github.com/fortran-lang/fpm", "ffe90aeea703820596bc58149f76f3c50a668819", "MIT License"),
    ("swift", "swift_nio_core"): ("https://github.com/apple/swift-nio", "b003027fc38b649a43e9aad77c3d4e4a2c5b6997", "Apache License 2.0"),
    ("swift", "swift_argument_parser"): ("https://github.com/apple/swift-argument-parser", "d225b6fe8aed45478d1e36e770bf269c5d48d3a9", "Apache License 2.0"),
    # 2026-11-25 (batch 3): legacy languages from burned estates first (CardDemo, DBB MortgageApplication, GenApp), then pli / apex / nix / scheme.
    ("bms", "carddemo_bms"): ("https://github.com/aws-samples/aws-mainframe-modernization-carddemo", "59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e", "Apache License 2.0"),
    ("bms", "dbb_mortgage_bms"): ("https://github.com/IBM/dbb", "ce2c1be58eb049e000c6627bd8273263fef0c606", "Apache License 2.0"),
    ("db2_sql", "carddemo_ddl"): ("https://github.com/aws-samples/aws-mainframe-modernization-carddemo", "59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e", "Apache License 2.0"),
    ("hlasm", "carddemo_hlasm"): ("https://github.com/aws-samples/aws-mainframe-modernization-carddemo", "59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e", "Apache License 2.0"),
    ("rexx", "dbb_mortgage_rexx"): ("https://github.com/IBM/dbb", "ce2c1be58eb049e000c6627bd8273263fef0c606", "Apache License 2.0"),
    ("rexx", "genapp_rexx"): ("https://github.com/cicsdev/cics-genapp", "63eca1b670d9199637bdc2ca7df6e4189a58c892", "Eclipse Public License 2.0"),
    ("pli", "dsf_pli_more"): ("https://github.com/navikt/DSF", "faade4961e316c89e8c312456bae411c63f1c482", "MIT License"),
    ("apex", "fflib_apex_common"): ("https://github.com/apex-enterprise-patterns/fflib-apex-common", "286d0d12b40f22b1cb41a5fb451d4a9dd690e11a", "BSD License"),
    ("nix", "angular_nix"): ("https://github.com/angular/angular", "9d76ac82290e047f1481fb38bd95233e951a77de", "MIT License"),
    ("scheme", "racket_scheme"): ("https://github.com/racket/racket", "afbc55a2ad3d98158c1cc8207be87936e3706c5a", "MIT License"),
    # 2026-11-25 (tier 1, batch 2): broaden csharp / swift / scala / dart / ruby / haskell / solidity / fortran. Copied verbatim from the pool
    # clone at its HEAD, evenly sampled across the named subtree; licenses read from each upstream's own license text.
    ("csharp", "runtime_linq"): ("https://github.com/dotnet/runtime", "aba46e33ea5ddd45d90e5c6a8b46bba6744ddc9a", "MIT License"),
    ("csharp", "powertoys_common"): ("https://github.com/microsoft/PowerToys", "4ce451edd0a66ba4fe1366ff6a912c30be59feb3", "MIT License"),
    ("csharp", "powershell_commands_utility"): ("https://github.com/PowerShell/PowerShell", "a17f1761eca57d90856062e35add0f013a1c703f", "MIT License"),
    ("swift", "vapor_sources"): ("https://github.com/vapor/vapor", "ff88583e10f02aa47be49e632d5179f89e855e03", "MIT License"),
    ("swift", "ghostty_macos"): ("https://github.com/ghostty-org/ghostty", "debcffbadb75221a030319c075fae12cfe114176", "MIT License"),
    ("scala", "cobrix_scala"): ("https://github.com/AbsaOSS/cobrix", "7200b77cdebb4244137f88b48e908acfc4ccbee1", "Apache License 2.0"),
    ("scala", "gradle_scala"): ("https://github.com/gradle/gradle", "db62c2f2b404217cb6a7eef2598c6e84ab08fa27", "Apache License 2.0"),
    ("dart", "dart_sdk_analyzer"): ("https://github.com/dart-lang/sdk", "eb59896079d9cda5351c2f713a22be89b9f9562c", "BSD License"),
    ("dart", "dart_sdk_language_tests"): ("https://github.com/dart-lang/sdk", "eb59896079d9cda5351c2f713a22be89b9f9562c", "BSD License"),
    ("ruby", "homebrew_ruby"): ("https://github.com/Homebrew/brew", "ff29aa966b3127a32e5637bde7d5c0195186d6d4", "BSD 2-Clause License"),
    ("ruby", "selenium_ruby"): ("https://github.com/SeleniumHQ/selenium", "549261ba1cccb1d3bfa662d35d7b144607abf51c", "Apache License 2.0"),
    ("haskell", "pandoc_writers"): ("https://github.com/jgm/pandoc", "7777de6adb166d92b4c9ee4b24054637ab8477b7", "GNU GPL v2.0"),
    ("solidity", "openzeppelin_tokens"): ("https://github.com/OpenZeppelin/openzeppelin-contracts", "9cfdccd35350f7bcc585cf2ede08cd04e7f0ec10", "MIT License"),
    ("fortran", "wrf_physics"): ("https://github.com/wrf-model/WRF", "f15568ccc1447780e3bd664b9f0196edd784bf33", "Public Domain"),
    # 2026-11-25 (tier 1, batch 1): broaden kotlin / matlab / makefile / objective-c. Copied verbatim from the pool clone at its HEAD;
    # licenses read from each upstream's own license text.
    ("kotlin", "retrofit_kotlin"): ("https://github.com/square/retrofit", "77e6ba21d9ba372d1b23ef29881912910da23347", "Apache License 2.0"),
    ("kotlin", "spring_boot_kotlin"): ("https://github.com/spring-projects/spring-boot", "5cecd3922fce651f13d16a85d8a29efaa7f44cfd", "Apache License 2.0"),
    ("kotlin", "gradle_kotlin"): ("https://github.com/gradle/gradle", "db62c2f2b404217cb6a7eef2598c6e84ab08fa27", "Apache License 2.0"),
    ("matlab", "fieldtrip_core"): ("https://github.com/fieldtrip/fieldtrip", "2f3917526e6a01d37fbb224a02618f4fc61d47d9", "GNU GPL v3.0"),
    ("matlab", "fieldtrip_plotting_utils"): ("https://github.com/fieldtrip/fieldtrip", "2f3917526e6a01d37fbb224a02618f4fc61d47d9", "GNU GPL v3.0"),
    ("makefile", "micropython_make"): ("https://github.com/micropython/micropython", "2dc2e30d98ee225070e990586526f8e43b3c95a2", "MIT License"),
    ("makefile", "cosmopolitan_build_mk"): ("https://github.com/jart/cosmopolitan", "eedf7d2db6e5ee0e228862690339c166a3f003a7", "ISC License"),
    ("objective-c", "afnetworking"): ("https://github.com/AFNetworking/AFNetworking", "d9f589cc2c1fe9d55eb5eea00558010afea7a41e", "present but unrecognized (see file)"),
    ("objective-c", "godot_ios"): ("https://github.com/godotengine/godot", "4a919adccf8e398aceca75399c539078c54fe97f", "present but unrecognized (see file)"),
    ("objective-c", "tensorflow_lite_objc"): ("https://github.com/tensorflow/tensorflow", "c21c40c048e9b35d032d31ce41809c2cadeb8fca", "Apache License 2.0"),
    # 2026-11-25: broaden the thin categories (agc_assembly / abap / yacc / m4). Every file copied verbatim from the pool clone at the
    # commit shown (git HEAD of the clone); licenses read from each upstream's own license text. Permissive, public-domain and GPL only.
    ("agc_assembly", "apollo-11_comanche055_cm"): ("https://github.com/chrislgarry/Apollo-11", "247dd7d0d1b0e7f9f270750ec08983e0a72e73e1", "Public Domain"),
    ("agc_assembly", "apollo-11_luminary099_lm"): ("https://github.com/chrislgarry/Apollo-11", "247dd7d0d1b0e7f9f270750ec08983e0a72e73e1", "Public Domain"),
    ("abap", "abap2xlsx"): ("https://github.com/abap2xlsx/abap2xlsx", "f33b94c8efbe3f5228aa6bdb85ecedf25e0b5def", "Apache License 2.0"),
    ("abap", "abapgit_ui_pages"): ("https://github.com/abapGit/abapGit", "951e2243efbf0dbbfb4978a4ffa182b77e2ee939", "MIT License"),
    ("abap", "abapgit_objects_core"): ("https://github.com/abapGit/abapGit", "951e2243efbf0dbbfb4978a4ffa182b77e2ee939", "MIT License"),
    ("yacc", "freebsd_yacc_lex"): ("https://github.com/freebsd/freebsd-src", "c70755bc0d8f703dbaa1520c15e8213a95847dd5", "BSD License"),
    ("yacc", "sqlite_lemon"): ("https://github.com/sqlite/sqlite", "f270460366134e350ad6e1509957f812c9700d2b", "Public Domain"),
    ("yacc", "prometheus_goyacc"): ("https://github.com/prometheus/prometheus", "cb3382314d63ed457279c9582cd6db63d0a06631", "Apache License 2.0"),
    ("yacc", "gnucobol_cobc"): ("https://github.com/paulsmith/gnucobol", "d139d06201cf0aba9d143e0f675f446c19603b36", "GNU GPL v3.0"),
    ("m4", "nasm_autoconf_macros"): ("https://github.com/netwide-assembler/nasm", "3cb6231581679a9ab1a8eeb0342375eb7002cebe", "BSD License"),
    ("m4", "libffi_racket"): ("https://github.com/racket/racket", "afbc55a2ad3d98158c1cc8207be87936e3706c5a", "present but unrecognized (see file)"),
    ("m4", "gnupg_m4"): ("https://github.com/gpg/gnupg", "9673bbc47bc006f360da6ce938c6ea682116c7e2", "GNU GPL v3.0"),
    # 2026-12-12 (#4108): seed missing validation-SVG languages (acs, zscript) and deepen thin signals
    # (markdown diagrams/code, pyserial/async-serial hardware, langgraph/chromadb/openai RAG, sklearn/numpy ML)
    # using strictly permissive (MIT / BSD-3-Clause) upstream repos.
    ("acs", "drrp"): ("https://github.com/DRRP-Team/DRRP", "fbe096a4591344cbcb9e02bb16f3498fe61c402b", "MIT License"),
    ("acs", "doom4doom"): ("https://github.com/MajorCooke/Doom4Doom", "ee145207cec0e252eb375db2f04261e846b6fc11", "MIT License"),
    ("acs", "metadoom"): ("https://github.com/TheKins/MetaDoom", "638444f1f6cf02b84178657d616e6d2528745c45", "BSD 3-Clause License"),
    ("zscript", "zjson"): ("https://github.com/RicardoLuis0/ZJSON", "75f2469b57d3401c5d70ad597ba56d7ee65f7180", "MIT License"),
    ("markdown", "mermaid_docs"): ("https://github.com/mermaid-js/mermaid", "37aed1afb1cba9288486adfc4e586b4785714bb1", "MIT License"),
    ("python", "pyserial_transfer"): ("https://github.com/PowerBroker2/pySerialTransfer", "52f1212150b45340787a1851318560ab681ba28e", "MIT License"),
    ("python", "async_serial"): ("https://github.com/zmitchell/async-serial", "043e7fb2c0b5577391f2baf982eb4da7887e2b58", "MIT License"),
    ("python", "advanced_rag_langgraph"): ("https://github.com/chitralputhran/Advanced-RAG-LangGraph", "ef78a564f1f51983077b2ee18cb8e6db2992823c", "MIT License"),
    ("python", "ramp_workflow_ml"): ("https://github.com/paris-saclay-cds/ramp-workflow", "9020b319e228619853999ec2ad1c7abaadd09a2e", "BSD 3-Clause License"),
}

# Hand-corrected matches for generically-named repo folders (e.g. "core",
# "zig") where automated name-matching found a same-named-but-wrong pool
# candidate. Verified by inspecting file contents against the pool clone
# (e.g. data/go/core/proc.go, mgc.go match golang/go's src/runtime/, not
# either of the automated matcher's two "core"-named candidates). Confidence
# stays "pool-reference", not "exact" -- this confirms the pool clone is
# plausibly the source by content inspection, not that it's the verified
# exact commit the original copy came from.
MANUAL_OVERRIDE = {
    ("go", "core"): ("https://github.com/golang/go", "d247ed00e498e9717fb7c80d126bee5a8afdb4e8",
                      "Automated matcher found two wrong same-depth 'core' candidates "
                      "(vuejs/core, home-assistant/core); contents (proc.go, mgc.go, "
                      "syscall_linux.go) are unmistakably Go's own runtime source."),
    ("zig", "zig"): ("https://github.com/ziglang/zig", "738d2be9d6b6ef3ff3559130c05159ef53336224",
                      "Automated matcher found a case-variant 'Zig' candidate "
                      "(TheAlgorithms/Zig, an algorithms-teaching repo); contents "
                      "(Compilation.zig, Sema.zig, InternPool.zig) are unmistakably the "
                      "self-hosting Zig compiler's own source."),
}

# Repo folders known to have real content but deliberately no license/commit
# to assert -- recorded as unknown by design, not by oversight.
KNOWN_UNKNOWN = {
    ("cobol", "aws-mainframe-modernization-carddemo"):
        "Embedded fixture inside che-che4z-lsp-for-cobol/tests/test_files/, not a standalone "
        "clone; upstream is publicly MIT-licensed but that has not been independently verified "
        "against this exact copy. See data/cobol/SOURCES.md caveats.",
    ("cobol", "gnucobol_internals"):
        "Pre-existing folder from before this audit tooling existed; original source clone/commit "
        "was not recorded at the time and cannot be reconstructed with confidence.",
    ("embedded_python", "meow_turtle"):
        "Original embedded-firmware content from the repo owner's personal LEGO-sorter project "
        "(\"Ninelives\"): RP2040/RP2350 MicroPython with PIO assembly embedded in Python via "
        "@rp2.asm_pio. Contributed directly, not cloned -- no upstream repo and no license file. "
        "Recorded unknown by design, not oversight.",
}

# ---------------------------------------------------------------------------
# Upstream verification pass (2026-09-30).
#
# Every corpus file was compared, by git blob hash, against the upstream
# repository on GitHub (tools/corpus_gate.py upstream --all), and each
# upstream's license was read from that repository. The three tables below
# record what that pass established. They are applied last, by
# apply_verified(), so they survive a regeneration whatever the pool holds.
# ---------------------------------------------------------------------------

# License confirmed against the upstream repository. These folders were
# recorded as None or "present but unrecognized" only because detect_license()
# does not know the file name (MIT-LICENSE, License.txt, copying.txt) or the
# license text. Values are SPDX ids.
VERIFIED_LICENSE = {
    ("apex", "apex-recipes"): "CC0-1.0",
    ("batch", "cpython"): "PSF-2.0",
    ("c", "cpython"): "PSF-2.0",
    ("cobol", "aws-mainframe-modernization-carddemo"): "Apache-2.0",
    ("cobol", "gnucobol_internals"): "GPL-3.0-or-later",
    ("cpp", "NVDA"): "GPL-2.0-only",
    ("cpp", "godot"): "MIT",
    ("csharp", "roslyn"): "MIT",
    ("html", "cpython_jinja"): "PSF-2.0",
    ("html", "polyglot_emscripten"): "PSF-2.0",
    ("html", "polyglot_vscode"): "MIT",
    ("javascript", "jquery"): "MIT",
    ("m4", "curl"): "curl",
    ("haskell", "xmonad_core"): "BSD-3-Clause",
    ("haskell", "aeson_core"): "BSD-3-Clause",
    ("apex", "fflib_apex_common"): "BSD-3-Clause",
    ("dart", "dart_sdk_analyzer"): "BSD-3-Clause",
    ("dart", "dart_sdk_language_tests"): "BSD-3-Clause",
    ("haskell", "pandoc_writers"): "GPL-2.0-or-later",
    ("matlab", "fieldtrip_core"): "GPL-3.0-or-later",
    ("objective-c", "afnetworking"): "MIT",
    ("objective-c", "godot_ios"): "MIT",
    ("m4", "libffi_racket"): "MIT",
    ("m4", "nasm_autoconf_macros"): "BSD-2-Clause",
    ("m4", "gnupg_m4"): "GPL-3.0-or-later",
    ("yacc", "gnucobol_cobc"): "GPL-3.0-or-later",
    ("perl", "bugzilla"): "MPL-2.0",
    ("perl", "mojo"): "Artistic-2.0",
    ("php", "magento2"): "OSL-3.0",
    ("php", "symfony"): "MIT",
    ("plaintext", "cpython"): "PSF-2.0",
    ("plaintext", "django"): "BSD-3-Clause",
    ("python", "twisted"): "MIT",
    ("python", "wtfpython"): "WTFPL",
    ("ruby", "rails"): "MIT",
    ("swift", "alamofire"): "MIT",
    ("xml", "apex"): "CC0-1.0",
    ("zig", "zig"): "MIT",
    # Folders that had no provenance entry at all before this pass.
    ("ada", "alire"): "GPL-3.0-only",
    ("ada", "functional"): "BSD-3-Clause",
    ("bms", "cbsa"): ("https://github.com/cicsdev/cics-banking-sample-application-cbsa", "46cbda52051d5cded017d72ad653df68b8ec1b60"),
    ("bms", "genapp"): ("https://github.com/cicsdev/cics-genapp", "63eca1b670d9199637bdc2ca7df6e4189a58c892"),
    ("csd", "cbsa"): ("https://github.com/cicsdev/cics-banking-sample-application-cbsa", "46cbda52051d5cded017d72ad653df68b8ec1b60"),
    ("csd", "carddemo"): "Apache-2.0",
    ("csd", "z_sms_gateway"): "Apache-2.0",
    ("db2_sql", "db2unit"): "GPL-3.0-only",
    ("hlasm", "che4z_hlasm"): "EPL-2.0",
    ("hlasm", "zecs"): "Apache-2.0",
    ("hlasm", "zopeneditor_sample"): "Apache-2.0",
    ("pli", "dsf_cics_admin"): "MIT",
    ("pli", "zopeneditor_sample"): "Apache-2.0",
    ("rexx", "ibm_z_zos"): "Apache-2.0",
    # Folders created or re-sourced on 2026-09-30.
    ("bms", "cbsa"): "EPL-2.0",
    ("bms", "genapp"): "EPL-2.0",
    ("csd", "cbsa"): "EPL-2.0",
    ("rexx", "hercules_hyperion"): "QPL-1.0",
    ("rexx", "hercules_390_hyperion"): "QPL-1.0",
    ("sql", "mediawiki_mysql"): "GPL-2.0-or-later",
    ("sql", "mediawiki_postgresql"): "GPL-2.0-or-later",
    ("sql", "spamassassin_mysql"): "Apache-2.0",
    ("sql", "sqlmap_postgresql"): "GPL-2.0-or-later",
    ("zig", "mach"): "Apache-2.0 OR MIT",
    # No license file upstream. Kept by the owner's decision (2026-09-30) on
    # the basis of CERN's 1993 public-domain release of its W3 software.
    ("objective-c", "worldwideweb"): "LicenseRef-Public-Domain",
}

# Upstream confirmed by content. Value is (url, commit). With a commit, every
# file in the folder is identical (apart from line endings) to a file in that
# repository at that commit: confidence "content-verified". With None, the
# files match the repository but no single commit holding all of them was
# found, so the entry still has no commit.
CONTENT_VERIFIED = {
    ("agc_assembly", "apollo-11"): ("https://github.com/chrislgarry/Apollo-11", "247dd7d0d1b0e7f9f270750ec08983e0a72e73e1"),
    ("ada", "alire"): ("https://github.com/alire-project/alire", "9d87a3f09613dbb4300e8841af1da1cf4002b7eb"),
    ("ada", "functional"): ("https://github.com/abitofhelp/functional", "c1ff2600a58b24bf482ec1e44fb63c58c1b1e293"),
    ("cobol", "aws-mainframe-modernization-carddemo"): ("https://github.com/eclipse-che4z/che-che4z-lsp-for-cobol", "dd1133952579575082914476fa699667b8790e1d"),
    ("cobol", "gnucobol_internals"): ("https://github.com/paulsmith/gnucobol", "d139d06201cf0aba9d143e0f675f446c19603b36"),
    ("cpp", "mlir"): ("https://github.com/tensorflow/tensorflow", "c21c40c048e9b35d032d31ce41809c2cadeb8fca"),
    ("bms", "cbsa"): ("https://github.com/cicsdev/cics-banking-sample-application-cbsa", "46cbda52051d5cded017d72ad653df68b8ec1b60"),
    ("bms", "genapp"): ("https://github.com/cicsdev/cics-genapp", "63eca1b670d9199637bdc2ca7df6e4189a58c892"),
    ("csd", "cbsa"): ("https://github.com/cicsdev/cics-banking-sample-application-cbsa", "46cbda52051d5cded017d72ad653df68b8ec1b60"),
    ("csd", "carddemo"): ("https://github.com/aws-samples/aws-mainframe-modernization-carddemo", "59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e"),
    ("csd", "z_sms_gateway"): ("https://github.com/philhp/Z-SMS-Gateway", "37fe29d4802817791357c026b7713edb30e01afc"),
    ("db2_sql", "db2unit"): ("https://github.com/angoca/db2unit", "f681cacd3773ff443168ad18b0026f0d7bf99f27"),
    ("fortran", "wrf"): ("https://github.com/wrf-model/WRF", "f15568ccc1447780e3bd664b9f0196edd784bf33"),
    ("hlasm", "che4z_hlasm"): ("https://github.com/eclipse-che4z/che-che4z-lsp-for-hlasm", "c083476819bec0d3267309972db18118e4e84253"),
    ("hlasm", "zecs"): ("https://github.com/walmartlabs/zECS", "6d6bcbbc89c9be086a58cb7ad2ff4d702e873d02"),
    ("hlasm", "zopeneditor_sample"): ("https://github.com/IBM/zopeneditor-sample", "41f70551d85233829a90f7891af2b56092b471c3"),
    ("hlo", "xla"): ("https://github.com/tensorflow/tensorflow", "c21c40c048e9b35d032d31ce41809c2cadeb8fca"),
    ("html", "cpython_jinja"): ("https://github.com/python/cpython", "1fd66eadd258223a0e3446b5b23ff2303294112c"),
    ("html", "odoo_mako"): ("https://github.com/odoo/odoo", "93095e1e9507fde18aefe91aac8c9cb53cadc2f3"),
    ("html", "polyglot_emscripten"): ("https://github.com/python/cpython", "1fd66eadd258223a0e3446b5b23ff2303294112c"),
    ("html", "polyglot_odoo"): ("https://github.com/odoo/odoo", "93095e1e9507fde18aefe91aac8c9cb53cadc2f3"),
    ("html", "polyglot_vscode"): ("https://github.com/microsoft/vscode", "a8d7dcd8683eef847562052b722d477b5134ef76"),
    ("html", "wordpress_blocks"): ("https://github.com/WordPress/WordPress", "5f913088f4a04816043be019737a6e4590eae845"),
    ("makefile", "freebsd"): ("https://github.com/freebsd/freebsd-src", "c70755bc0d8f703dbaa1520c15e8213a95847dd5"),
    ("pli", "dsf_cics_admin"): ("https://github.com/navikt/DSF", "faade4961e316c89e8c312456bae411c63f1c482"),
    ("pli", "zopeneditor_sample"): ("https://github.com/IBM/zopeneditor-sample", "41f70551d85233829a90f7891af2b56092b471c3"),
    ("rexx", "hercules_hyperion"): ("https://github.com/SDL-Hercules-390/hyperion", "eae2a6f46f6f58de26dca064b347c4d2fad555e4"),
    ("rexx", "hercules_390_hyperion"): ("https://github.com/hercules-390/hyperion", "bec74e3a3dc26acb251eb820b3aeafcee0576b88"),
    ("rexx", "ibm_z_zos"): ("https://github.com/IBM/IBM-Z-zOS", "353ff171e2e6f9d881cadf4ca57c53f3b875c9aa"),
    ("solidity", "openzeppelin"): ("https://github.com/OpenZeppelin/openzeppelin-contracts", "9cfdccd35350f7bcc585cf2ede08cd04e7f0ec10"),
    ("sql", "mediawiki_mysql"): ("https://github.com/wikimedia/mediawiki", "8863834e673e4f297bfbc40cd4d54ee9027ad876"),
    ("sql", "mediawiki_postgresql"): ("https://github.com/wikimedia/mediawiki", "8863834e673e4f297bfbc40cd4d54ee9027ad876"),
    ("sql", "spamassassin_mysql"): ("https://github.com/apache/spamassassin", "d225e0485d55649745cb7bba3f646073dd10e009"),
    ("sql", "sqlmap_postgresql"): ("https://github.com/sqlmapproject/sqlmap", "c310c695a100268f8b91613c33e0541a6e5cda17"),
    ("tabular", "csv_erp"): ("https://github.com/odoo/odoo", "93095e1e9507fde18aefe91aac8c9cb53cadc2f3"),
    ("tabular", "tsv_genomics"): ("https://github.com/igvteam/igv.js", "020ed83d7371c3b9a361766b68c280592bc1e574"),
    # Pool-reference entries whose recorded commit postdated the copy; re-pinned
    # to a commit that holds every file (2026-09-30).
    ("rust", "bevy"): ("https://github.com/bevyengine/bevy", "45e454a83bffd7a496621ba77bc3429fa472733d"),
    ("perl", "exiftool"): ("https://github.com/exiftool/exiftool", "de11d240cf7e521e939a0575a128ffe01b63be05"),
    ("php", "wordpress"): ("https://github.com/WordPress/WordPress", "a7d2707212442acbf2840c54f60f1f572cf42ac5"),
    ("rust", "tokio"): ("https://github.com/tokio-rs/tokio", "1fc450aefba4b05cdff9b7825ca5e39cccb3780e"),
    ("zig", "tigerbeetle"): ("https://github.com/tigerbeetle/tigerbeetle", "b58f468cf951533307d151c0f0f94078b4eff182"),
    ("typescript", "vscode"): ("https://github.com/microsoft/vscode", "4370953ab5117ccc41f5a1f38324a5c1bf010ef9"),
    ("typescript", "typescript_compiler"): ("https://github.com/microsoft/TypeScript", "7b8cb3bdf82f400642b73173f941335775d6f730"),
    ("xml", "apex"): ("https://github.com/trailheadapps/apex-recipes", "3462c7d4bd72998b97da95bd613913a944c4bc0d"),
    # Files come from several Mach versions that never coexisted in one commit.
    ("zig", "mach"): ("https://github.com/hexops/mach", None),
    ("yacc", "freebsd"): ("https://github.com/freebsd/freebsd-src", "c70755bc0d8f703dbaa1520c15e8213a95847dd5"),
}

# Written for this repository, not copied from anywhere. No upstream to
# record; covered by this repository's own license.
ORIGINAL_WORK = {
    ("embedded_python", "meow_turtle"),
    ("html", "baseline"),
    ("json", "baseline"),
    ("protobuf", "baseline"),
    ("sql", "baseline"),
    ("tabular", "baseline"),
    ("tabular", "devsecops_payloads"),
    ("text", "baseline"),
}

CONTENT_VERIFIED_NOTE = (
    "Verified by content on 2026-09-30: every file is identical, apart from line "
    "endings, to a file in this repository at this commit."
)
REPO_ONLY_NOTE = (
    "Upstream repository confirmed by content on 2026-09-30, but no single commit "
    "holding every file was found, so no commit is recorded."
)


def apply_verified(entries):
    """Overlay the 2026-09-30 upstream verification onto generated entries."""
    for e in entries:
        key = (e["category"], e["repo"])
        if key in ORIGINAL_WORK:
            e["origin"] = "original"
            e["confidence"] = "original"
            e["license"] = "Apache-2.0"
            e["note"] = "Written for this repository, not copied from an upstream."
        if key in CONTENT_VERIFIED and e["confidence"] != "exact":
            e["url"], e["commit"] = CONTENT_VERIFIED[key]
            if e["commit"]:
                e["confidence"] = "content-verified"
                e["note"] = CONTENT_VERIFIED_NOTE
            else:
                e["note"] = REPO_ONLY_NOTE
        if key in VERIFIED_LICENSE:
            e["license"] = VERIFIED_LICENSE[key]
    return entries


LICENSE_SIGNATURES = [
    ("MIT License", re.compile(r"\bMIT License\b", re.I)),
    ("Apache License 2.0", re.compile(r"Apache License,?\s*Version 2\.0", re.I)),
    ("GNU GPL v3.0", re.compile(r"GNU GENERAL PUBLIC LICENSE\s*\n?\s*Version 3", re.I)),
    ("GNU GPL v2.0", re.compile(r"GNU GENERAL PUBLIC LICENSE\s*\n?\s*Version 2", re.I)),
    ("GNU LGPL", re.compile(r"GNU LESSER GENERAL PUBLIC LICENSE", re.I)),
    ("BSD License", re.compile(r"Redistribution and use in source and binary forms", re.I)),
    ("ISC License", re.compile(r"\bISC License\b|Permission to use, copy, modify, and/or distribute this software for any", re.I)),
    ("PostgreSQL License", re.compile(r"Permission to use, copy, modify, and distribute this software and its\s+documentation for any purpose, without fee, and without a written agreement", re.I)),
    ("Mozilla Public License 2.0", re.compile(r"Mozilla Public License,?\s*v\.?\s*2\.0", re.I)),
    ("Eclipse Public License 2.0", re.compile(r"Eclipse Public License\s*-?\s*v\.?\s*2\.0", re.I)),
    ("Eclipse Public License 1.0", re.compile(r"Eclipse Public License\s*-?\s*v\.?\s*1\.0", re.I)),
    ("Creative Commons", re.compile(r"Creative Commons", re.I)),
    ("CDDL", re.compile(r"Common Development and Distribution License", re.I)),
    ("Public Domain", re.compile(r"public domain", re.I)),
]


def normalize(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def detect_license(repo_dir):
    for pattern in ("LICENSE*", "COPYING*", "COPYRIGHT*", "license*"):
        for f in repo_dir.glob(pattern):
            if f.is_file():
                try:
                    text = f.read_text(errors="ignore")[:4000]
                except Exception:
                    continue
                for label, rx in LICENSE_SIGNATURES:
                    if rx.search(text):
                        return label, f.name
                return "present but unrecognized (see file)", f.name
    return None, None


def find_pool_matches(pool_root, repo_name, max_depth=3):
    pool_root = Path(pool_root)
    if not pool_root.exists():
        return []
    target = normalize(repo_name)
    matches = []
    base_depth = len(pool_root.parts)
    for dirpath, dirnames, _ in os.walk(pool_root):
        depth = len(Path(dirpath).parts) - base_depth
        if depth >= max_depth:
            dirnames[:] = []
            continue
        dirnames[:] = [d for d in dirnames if d not in (".git", ".gitgalaxy")]
        for d in list(dirnames):
            if normalize(d) == target:
                matches.append(Path(dirpath) / d)
    # Shallowest path first: os.walk's traversal order is filesystem-dependent,
    # not depth-ordered, so without this a nested vendored copy could easily
    # win over the genuine top-level clone by luck of directory-entry order.
    matches.sort(key=lambda p: len(p.parts))
    return matches


def git_info(repo_path):
    if not (repo_path / ".git").exists():
        return None, None
    try:
        url = subprocess.run(
            ["git", "-C", str(repo_path), "remote", "get-url", "origin"],
            capture_output=True, text=True, timeout=10,
        ).stdout.strip() or None
        commit = subprocess.run(
            ["git", "-C", str(repo_path), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=10,
        ).stdout.strip() or None
        return url, commit
    except Exception:
        return None, None


def audit_provenance(data_root, pool_root=DEFAULT_POOL_PATH):
    data_root = Path(data_root).resolve()
    entries = []
    pool_available = Path(pool_root).exists()
    if not pool_available:
        print(f"NOTE: pool path {pool_root} not found on this machine -- "
              f"skipping pool name-matching, only local LICENSE detection + "
              f"hardcoded exact/known-unknown entries will be used.\n")

    for lang_dir in sorted(p for p in data_root.iterdir() if p.is_dir()):
        category = lang_dir.name
        repo_dirs = sorted(p for p in lang_dir.iterdir() if p.is_dir())
        for repo_dir in repo_dirs:
            repo_name = repo_dir.name
            file_count = sum(1 for _ in repo_dir.rglob("*") if _.is_file())
            key = (category, repo_name)

            if key in EXACT_PROVENANCE:
                url, commit, license_name = EXACT_PROVENANCE[key]
                entries.append({
                    "category": category, "repo": repo_name, "path": str(repo_dir.relative_to(data_root.parent)),
                    "files": file_count, "url": url, "commit": commit,
                    "license": license_name, "confidence": "exact", "note": None,
                })
                continue

            if key in MANUAL_OVERRIDE:
                url, commit, note = MANUAL_OVERRIDE[key]
                license_name, _ = detect_license(repo_dir)
                entries.append({
                    "category": category, "repo": repo_name, "path": str(repo_dir.relative_to(data_root.parent)),
                    "files": file_count, "url": url, "commit": commit,
                    "license": license_name, "confidence": "pool-reference", "note": note,
                })
                continue

            if key in KNOWN_UNKNOWN:
                license_name, _ = detect_license(repo_dir)
                entries.append({
                    "category": category, "repo": repo_name, "path": str(repo_dir.relative_to(data_root.parent)),
                    "files": file_count, "url": None, "commit": None,
                    "license": license_name, "confidence": "unknown", "note": KNOWN_UNKNOWN[key],
                })
                continue

            license_name, license_file = detect_license(repo_dir)
            candidates = find_pool_matches(pool_root, repo_name) if pool_available else []

            # Not every same-named directory is a usable git clone -- e.g. a
            # pypi_top_200/<pkg> snapshot is a flat pip-installed package with no
            # .git at all. Only candidates that actually resolve to a remote URL
            # are real matches; try shallowest-first among *those*.
            git_candidates = []
            for c in candidates:
                url, commit = git_info(c)
                if url:
                    git_candidates.append((c, url, commit))

            if git_candidates:
                chosen_path, url, commit = git_candidates[0]
                if not license_name:
                    # Fall back to the matched pool clone's own LICENSE -- still not
                    # proof this exact governs these specific copied files, but a
                    # reasonable inference worth surfacing rather than leaving blank.
                    pool_license, pool_license_file = detect_license(chosen_path)
                    if pool_license:
                        license_name = f"{pool_license} (from pool clone's {pool_license_file}, not found locally)"
                note = None
                min_depth = len(chosen_path.parts)
                tied = [gc for gc in git_candidates if len(gc[0].parts) == min_depth]
                if len(tied) > 1:
                    # Genuine ambiguity: multiple *valid git* candidates at the same
                    # (shallowest) depth, so "prefer shallowest" doesn't disambiguate.
                    note = (f"AMBIGUOUS: {len(tied)} same-named git clones at the same depth "
                            f"({', '.join(str(gc[0]) for gc in tied)}); using the first "
                            f"arbitrarily. Needs human review.")
                elif len(git_candidates) > 1:
                    note = (f"{len(git_candidates) - 1} deeper same-named git clone(s) also found "
                            f"(likely vendored copies within other projects, not used): "
                            f"{', '.join(str(gc[0]) for gc in git_candidates[1:])}.")
                entries.append({
                    "category": category, "repo": repo_name, "path": str(repo_dir.relative_to(data_root.parent)),
                    "files": file_count, "url": url, "commit": commit,
                    "license": license_name, "confidence": "pool-reference", "note": note,
                })
                continue

            entries.append({
                "category": category, "repo": repo_name, "path": str(repo_dir.relative_to(data_root.parent)),
                "files": file_count, "url": None, "commit": None,
                "license": license_name,
                "confidence": "unknown",
                "note": "No confidently-matched pool clone found." + (
                    f" Local license file detected ({license_file})." if license_file else " No local license file either."
                ),
            })

    return apply_verified(entries)


def print_provenance_summary(entries):
    by_confidence = defaultdict(int)
    for e in entries:
        by_confidence[e["confidence"]] += 1
    print("--- PROVENANCE COVERAGE ---")
    print(f"Total repo-folders audited: {len(entries)}")
    for level in ("exact", "content-verified", "pool-reference", "original", "unknown"):
        print(f"  {level:>15}: {by_confidence.get(level, 0)}")
    ambiguous = [e for e in entries if e.get("note") and "AMBIGUOUS" in e["note"]]
    if ambiguous:
        print(f"\n  {len(ambiguous)} entries flagged AMBIGUOUS -- needs human review before trusting:")
        for e in ambiguous:
            print(f"    - {e['path']}: {e['note']}")


if __name__ == "__main__":
    # Smart Path Resolution
    script_dir = Path(__file__).parent.resolve()

    args = sys.argv[1:]
    provenance_mode = "--provenance" in args
    args = [a for a in args if a != "--provenance"]

    # 1. Did the user provide a specific path?
    if args:
        target = Path(args[0]).resolve()
    # 2. Is the script being run from inside the 'tools' directory?
    elif script_dir.name == "tools":
        target = script_dir.parent / "data"
    # 3. Otherwise, look for the 'data' folder in the current directory
    else:
        target = Path.cwd() / "data"
        if not target.exists():
            target = Path.cwd()

    if not target.exists():
        print(f"Error: Target path '{target}' does not exist.")
        sys.exit(1)

    if provenance_mode:
        print(f"=== PROVENANCE AUDIT: {target} ===\n")
        entries = audit_provenance(target)
        out_path = target / "PROVENANCE.json"
        out_path.write_text(json.dumps(entries, indent=2))
        print(f"Wrote {len(entries)} entries to {out_path}\n")
        print_provenance_summary(entries)
        sys.exit(0)

    print(f"=== PHYSICAL DISK AUDIT: {target} ===\n")

    total, exts = audit_physical_disk(target)

    print(f"--- ABSOLUTE TOTAL FILES: {total} ---\n")

    print("--- COMPOSITION BY EXTENSION (Complete) ---")
    sorted_exts = sorted(exts.items(), key=lambda x: x[1], reverse=True)
    for ext, count in sorted_exts:
        print(f"{count:>7}  {ext}")
