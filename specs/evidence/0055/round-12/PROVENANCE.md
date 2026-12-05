# 0055 build review: the terminal record of the accepted round-12 package

The implementation was ACCEPTED at external round 12 (2026-12-05): specs/0055 v0.5.17, the verdict banked verbatim in the coordination
repository as `outbox/archive/0055-round12-verdict-verbatim.md` (body sha16 bc9a6ee2b9d4a4a7, banked at coordination 5a3f1fb). The
accepted artifact is the package `0055-round12-review-package.tar.gz`, sha256
`aa59f6dec2dfb48c5414334de30d1abb04fafa5030a6674939e0fd31dd8227d3`, pin `8ac7f1446c185574f64ba433c801c1569336a9d9`.

The files beside this one are BYTE COPIES of the sealed package's own members, unmodified. Each equals its line in the package's
SHA256SUMS, which is itself copied here byte for byte. They are kept because they hold what no version cell carries: every disclosure
(README.md), the pin and its runs (PIN.txt), the finding-to-fix mapping (BRIEF.md), and the shifted-clock lane's manifest and note. The
verdict's rule forward asks for them: "Keep the present archive layout, exact manifest coverage, explicit superseded-run disclosures and
historical fixtures. Retain `RUNS.sha256` alongside the inline phase digests."

| file here | member of the package | sha256 (equals the package's SHA256SUMS line) |
|---|---|---|
| `README.md` | `README.md` | `8cf6d9788ec79d6027dadb62bcd738d758ab31cc733b9fb72b196ae51f5787ad` |
| `PIN.txt` | `PIN.txt` | `05aa47523c043b6324932f83c50d989ca8ec68cb81067bd59e526aff21e8fb4c` |
| `BRIEF.md` | `BRIEF.md` | `2248c02fdaea99127e5d7e1e2ce929c3d07283b2a0d06f2f37f14d9bfd176e5e` |
| `shifted-clock-RUNS.sha256` | `build/shifted-clock/RUNS.sha256` | `87d42ab3665265168497af981c3274b523a28fb5de5250750eac2fd058042bc8` |
| `shifted-clock-NOTE.md` | `build/shifted-clock/NOTE.md` | `5b18149f9a97e03bedad25c1dfb97505e379b6d8042692acd0a6c180b1359550` |
| `SHA256SUMS` | `SHA256SUMS` (the package's manifest, which lists every member but itself) | `a25697f68700f281c6adcc19a319105914c0ef7b2546efd55ba95490ef6494c3` |

To check a copy against the archived package: `tar -xzf 0055-round12-review-package.tar.gz`, then
`cd 0055-round12-review-package && sha256sum -c SHA256SUMS` and `cmp` each member with its copy here.
