<p align="center">
  <img src=".github/assets/banner.png" alt="Rattle Index" width="100%">
</p>

<p align="center">
  <a href="https://safdafang.github.io/rattle-index"><img src="https://img.shields.io/badge/site-rattle--index-d14d2b?style=flat-square" alt="Site"></a>
  <a href="index.json"><img src="https://img.shields.io/badge/entries-186-1e2124?style=flat-square" alt="Entries"></a>
  <a href="https://safdafang.github.io/rattle-index/verification/"><img src="https://img.shields.io/badge/proved%20(static)-97-1d7347?style=flat-square" alt="Proved"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/data-CC0%201.0-1e2124?style=flat-square" alt="CC0 1.0"></a>
</p>

<p align="center">
  <strong>Every crate, AnTT formal model, toolchain and program for the <a href="https://github.com/anthropics/rattle">Rattle</a> ecosystem.</strong><br>
  <a href="https://safdafang.github.io/rattle-index">Browse the site</a> &middot; <a href="https://safdafang.github.io/rattle-index/verification/">Verification matrix</a> &middot; <a href="index.json">index.json</a> &middot; <a href="CONTRIBUTING.md">Add a project</a>
</p>

Tracking **186** projects (174 Rattle, 59 AnTT, 97 statically proved without axioms or `proved = False`).
The index links to upstream repositories and never hosts, mirrors or vendors external code.

## Categories

- [Formal models and specs](#formal-models-and-specs) (5)
- [Proof libraries and mathematics](#proof-libraries-and-mathematics) (2)
- [Verification and auditing](#verification-and-auditing) (8)
- [Compilers, VMs and runtimes](#compilers-vms-and-runtimes) (19)
- [Cryptography and security](#cryptography-and-security) (23)
- [Networking and web](#networking-and-web) (10)
- [Databases and storage](#databases-and-storage) (4)
- [Compression and archives](#compression-and-archives) (2)
- [Encoding and serialization](#encoding-and-serialization) (7)
- [Text and parsing](#text-and-parsing) (7)
- [Math and science](#math-and-science) (9)
- [Graphics, audio and media](#graphics-audio-and-media) (10)
- [OS, kernels and system](#os-kernels-and-system) (6)
- [Domain-specific](#domain-specific) (22)
- [Toolchains, builds and packaging](#toolchains-builds-and-packaging) (14)
- [Editor support](#editor-support) (5)
- [Agent tooling and skills](#agent-tooling-and-skills) (6)
- [Applications](#applications) (6)
- [Benchmarks](#benchmarks) (7)
- [Learning and examples](#learning-and-examples) (14)

## Formal models and specs

_Machine-checked specifications and formal models of protocols, ISAs, virtual machines and systems in AnTT or Rattle._

| Project | Ecosystem | Kind | Verification | Stars | License | Description |
|---|---|---|---|---:|---|---|
| [percolator-antt](https://github.com/aeyakovenko/percolator-antt) | AnTT | Proof lib | AnTT proved | 13 | Apache-2.0 | Standalone AnTT port of the Percolator perpetuals protocol from Lean, modeling ABI-compatible layouts and proving user-level invariants across arbitrary operation sequences on top of svm-antt. |
| [svm-antt](https://github.com/aeyakovenko/svm-antt) | AnTT | Proof lib | AnTT proved | 4 | Apache-2.0 | Standalone AnTT formalization of the Solana runtime and sBPF v3 ISA, covering accounts, CPI, SPL state transitions and shared verification lemmas ported from lean-svm. |
| [formspec](https://github.com/shiqimei/formspec) | Rattle + AnTT | App | End-to-end | 1 | none | Requirements specification DSL implemented in Rattle that encodes domain units and business rules, runs concrete scenarios and generates AnTT contracts to verify implementations. |
| [opus-client](https://github.com/opus-genesis/opus-client) | Rattle + AnTT | App | With axioms | 0 | Apache-2.0 | Solana Virtual Machine execution engine and large-scale AnTT specification pairing Rattle crates with translated SVM proofs and binding lemmas. |
| [rattle-svm (ZODs-Labs)](https://github.com/ZODs-Labs/rattle-svm) | AnTT | Proof lib | AnTT proved | 0 | Apache-2.0 | Large AnTT specification corpus (over one hundred modules) modeling Solana runtime semantics and validating the model against real validator behavior. |

## Proof libraries and mathematics

_Reusable AnTT lemmas, mathematical libraries, type-theory formalizations and proof tactics._

| Project | Ecosystem | Kind | Verification | Stars | License | Description |
|---|---|---|---|---:|---|---|
| [antt-gauss](https://github.com/kaito-zero/antt-gauss) | AnTT | Proof lib | AnTT proved | 0 | MIT | Compact standalone AnTT formalization proving Gauss's arithmetic series sum formula via structural induction. |
| [AnTT-lemma-search](https://github.com/ozayyyy/AnTT-lemma-search) | AnTT | Tool | N/A | 0 | Apache-2.0 | Hoogle and Loogle-inspired theorem search CLI and browser UI indexing AnTT's stdlib and 230k translated Mathlib lemmas for lookup via identifier, type signature or goal shape. |

## Verification and auditing

_Proof-cheat detectors, trust-base auditors, specification checkers and differential verification tools._

| Project | Ecosystem | Kind | Verification | Stars | License | Description |
|---|---|---|---|---:|---|---|
| [rattle (New1Direction hardened fork)](https://github.com/New1Direction/rattle) | Rattle + AnTT | Fork | N/A | 2 | Apache-2.0 | Hardened fork combining Apple Silicon AnTT caching, Stage-5 Linux container builds and rattle-gate for spec-locking, adversarial spec-hacking tests and repair loops. |
| [rattle-specgap](https://github.com/Mukkandi-Sridhar/rattle-specgap) | Rattle + AnTT | Tool | N/A | 2 | Apache-2.0 | Auditing harness performing differential testing between AnTT's fast and proved kernels while surfacing gaps between formal specifications and developer intent. |
| [codeql-rattle](https://github.com/flisk-sh/codeql-rattle) | Rattle | Tool | N/A | 1 | MIT | Static Rattle and Bazel analyzer published as a GitHub Marketplace action that flags proved = False targets, unproved lists and axioms in SARIF for GitHub Code Scanning. |
| [rattle-assure](https://github.com/EuanSmith2/rattle-assure) | Rattle + AnTT | Tool | N/A | 1 | Apache-2.0 | Cross-platform CLI, GitHub Action and MCP plugin that detects weakened contracts, dropped #[total] marks, added axioms and proved = False regressions in diffs. |
| [rattle-audit](https://github.com/dhruvildarji/rattle-audit) | Rattle + AnTT | Tool | N/A | 1 | Apache-2.0 | Trust-base auditor and mutation tester (rattle-audit and rattle-mutate) highlighting remaining human-review obligations and weak contracts that still admit mutated implementations. |
| [Rattle-Attest](https://github.com/ozayyyy/Rattle-Attest) | Rattle + AnTT | Tool | N/A | 0 | Apache-2.0 | Proof SBOM and CI gate that parses verdict axiom artifacts and AnTT JSON reports to diff trust bases and fail builds on newly introduced axioms or FFI boundaries. |
| [rattle-contract-review](https://github.com/TheTradoor/rattle-contract-review) | Rattle | Tool | End-to-end | 0 | Apache-2.0 | Contract diffing tool using Rattle's own syntax parser compiled as a Rattle binary plus a Python Git wrapper that follows symlinks so edited contracts cannot hide from diffs. |
| [SpecGuard](https://github.com/ozayyyy/SpecGuard) | Rattle + AnTT | Tool | N/A | 0 | Apache-2.0 | Static contract linter flagging vacuous or misleading Rattle specifications, accidental pattern-binder captures, proved = False targets and FFI trust boundaries with SARIF output. |

## Compilers, VMs and runtimes

_Forks of the Rattle compiler, alternative backends, interpreters, virtual machines and language ports._

| Project | Ecosystem | Kind | Verification | Stars | License | Description |
|---|---|---|---|---:|---|---|
| [Open Rattles (community fork)](https://github.com/openrattleorg/rattle) | Rattle + AnTT | Fork | N/A | 55 | Apache-2.0 | Active community-governed fork accepting human and agent PRs with an RFC process, structured CI gates and early UI/frontend experiments. |
| [Rattle-Svm](https://github.com/RattleSolana/rattlec) | Rattle | Tool | N/A | 46 | Apache-2.0 | Standalone compiler translating .rt Rattle programs directly into deployable Solana sBPF v3 .so executables without LLVM or rustc, with Linux, macOS, Windows and Wasm builds. |
| [rattle (punnerud macOS fork)](https://github.com/punnerud/rattle-macos) | Rattle | Fork | N/A | 17 | Apache-2.0 | Work-in-progress fork porting Rattle to build and emit native Apple Silicon arm64 Mach-O binaries on macOS without Docker or Rosetta. |
| [rattlesnake](https://github.com/BastianMIllan/rattlesnake) | Rattle | App | End-to-end | 10 | Apache-2.0 | Solana sBPF virtual machine interpreter implemented in Rattle and proved equivalent to a formal sBPF semantics, differentially tested against Agave 4.3.2. |
| [rattle (rattlelang community fork)](https://github.com/rattlelang/rattle) | Rattle + AnTT | Fork | N/A | 7 | Apache-2.0 | Community-maintained continuation fork tracking upstream anthropics/rattle with open contribution workflows and cross-platform AnTT verdict checks. |
| [rattle (xymoxy Apple Silicon fork)](https://github.com/xymoxy/rattle) | Rattle + AnTT | Fork | N/A | 6 | Apache-2.0 | Self-hosted native arm64-macos fork featuring a pure-Rattle 64-bit Mach-O and ad-hoc codesign emitter, SIMD VectorOp codegen and embedded AnTT formal prover. |
| [rattle-arm64 (bruce3401 fork)](https://github.com/bruce3401/rattle-arm64) | Rattle | Fork | N/A | 4 | Apache-2.0 | Fork of anthropics/rattle exploring a native macOS Apple Silicon backend that lowers typed reference MIR directly to ARM64 assembly and Mach-O executables. |
| [rattle-wasm (backend)](https://github.com/mikamika06/rattle-wasm) | Rattle | Tool | N/A | 4 | Apache-2.0 | Out-of-tree WebAssembly code generator compiled with Rattle itself that lowers Rattle programs to Wasm modules runnable in Node and browsers. |
| [jattle](https://github.com/crutcher/jattle) | Rattle | App | End-to-end | 1 | MIT | Early-stage reimplementation of Julia's core language and syntax crates in Rattle with incremental AnTT specifications and verification milestones. |
| [elf-in-browser](https://github.com/mikamika06/elf-in-browser) | Rattle | Tool | N/A | 0 | MIT | Client-side WebAssembly x86-64 user-mode emulator letting browsers execute unmodified static Linux executables emitted by the Rattle compiler without a server. |
| [OpenRattle (fork)](https://github.com/Tom-R-Main/OpenRattle) | Rattle + AnTT | Fork | N/A | 0 | Apache-2.0 | Independent Apache 2.0 community continuation fork tracking upstream anthropics/rattle commit 3237c1496 for ongoing compiler, AnTT and x86-model development. |
| [rattle (irvinebroque Wasm fork)](https://github.com/irvinebroque/rattle) | Rattle | Fork | N/A | 0 | Apache-2.0 | Compiler fork adding experimental wasm32 and Emscripten build targets capable of running upstream Rattle programs such as the ray tracer directly on Cloudflare Workers. |
| [rattle (SamG-Coder GPU/Win64 fork)](https://github.com/SamG-Coder/rattle) | Rattle | Fork | N/A | 0 | Apache-2.0 | Fork adding an experimental Win64 host backend and a direct Rattle-to-SPIR-V compiler for vertex, fragment and compute GPU shaders. |
| [rattle (wcygan AArch64 fork)](https://github.com/wcygan/rattle) | Rattle + AnTT | Fork | N/A | 0 | Apache-2.0 | Compiler fork exploring AArch64 Linux ELF and macOS Mach-O emitters, a Lean arm64 processor model, mir-dump diagnostics and verified KV/WAL experiments. |
| [rattle (zwade macOS cache fork)](https://github.com/zwade/rattle) | AnTT | Fork | N/A | 0 | Apache-2.0 | Targeted fork fixing AnTT's proof-cache build ID lookup on macOS by reading Mach-O LC_UUID headers via current_exe() instead of Linux /proc/self/exe. |
| [rattle-arm64 (ari92p fork)](https://github.com/ari92p/rattle-arm64) | Rattle | Fork | N/A | 0 | Apache-2.0 | Experimental compiler fork adding an ARM64 emitter and native Mach-O code generation for Apple Silicon, lowering typed reference MIR with conditionals and comparisons. |
| [rattle-lang (rudycelekli fork)](https://github.com/rudycelekli/rattle-lang) | Rattle + AnTT | Fork | N/A | 0 | Apache-2.0 | Independent continuation fork of anthropics/rattle adding reproducible build documentation, contributor quickstarts and automated smoke tests. |
| [rattle-macos (fork)](https://github.com/s-0-a-r/rattle-macos) | Rattle + AnTT | Fork | N/A | 0 | Apache-2.0 | Personal macOS Apple Silicon fork patching antt-elab to read Mach-O LC_UUID build IDs for native on-disk proof caching alongside Lima Rosetta bootstrap configs. |
| [rattle.wasm (i098 fork)](https://github.com/i098/rattle.wasm) | Rattle | Fork | N/A | 0 | Apache-2.0 | Experimental compiler fork adding a wasm64-wasi target and baseline differential oracle to anthropics/rattle. |

## Cryptography and security

_Hashes, ciphers, signatures, post-quantum schemes, TLS and security-critical verified primitives._

| Project | Ecosystem | Kind | Verification | Stars | License | Description |
|---|---|---|---|---:|---|---|
| [btc-pq-antt](https://github.com/quantumkets385/btc-pq-antt) | AnTT | Proof lib | AnTT proved | 0 | none | Executable AnTT models contrasting unkeyed versus key-bound multi-key SHRINCS state storage for Bitcoin BIP-363, bundled with an Apple Silicon build script. |
| [coldrattle](https://github.com/augustesirois/coldrattle) | AnTT | Proof lib | AnTT proved | 0 | Apache-2.0 | Post-quantum Solana vault specification and proofs in AnTT using SHA-256 Winternitz one-time signatures, verified down to deployed sBPF bytecode over svm-antt. |
| [rattle-base32](https://github.com/dalangdalang934/rattle-base32) | Rattle | Crate | End-to-end | 0 | MIT | RFC 4648 Base32 secret decoder and RFC 6238 TOTP dynamic-truncation crate proving digest index bounds and modulo code range constraints in AnTT. |
| [rattle-composite-mldsa](https://github.com/mikekelly/rattle-composite-mldsa) | Rattle | Crate | End-to-end | 0 | MIT | All three RFC 10073 composites that pair ML-DSA with P-384 ECDSA or Ed448, built on sibling Rattle crates: M′ construction, key and signature layouts and the ECDSA and Ed448 parts carry proofs, while the ML-DSA halves are tested against Appendix E and OpenSSL. |
| [rattle-crypto](https://github.com/safdafang/rattle-crypto) | Rattle | Crate | End-to-end | 0 | Apache-2.0 | Thirteen-crate cryptography workspace in Rattle with FIPS 203 ML-KEM-768, algebraic GF(2^255-19), Poly1305, and Z_3329 proofs, safe 8-way u32x8 SIMD for BLAKE3 and ChaCha20, strict Ed25519/X25519, SHA-3/SHAKE, AEAD, and OpenSSL 3 differential testing. |
| [rattle-ed448](https://github.com/mikekelly/rattle-ed448) | Rattle | Crate | End-to-end | 0 | MIT | Ed448 key derivation, signing and verification on fiat-crypto's p448 field and rattle-sha3's verified SHAKE256. Proved against a projective spec, and against an affine RFC 8032 spec given a single named Edwards group-law hypothesis. |
| [rattle-http](https://github.com/mikekelly/rattle-http) | Rattle | Crate | End-to-end | 0 | MIT | Hub of the rattle-cat effort: its pinned PQ TLS/ACME profile, cross-crate contracts, a composition argument with an explicit ledger of what remains unproved, and a small crate that records every ML-DSA call per operation so callers can cite a fresh log entry in proofs. |
| [rattle-jose](https://github.com/mikekelly/rattle-jose) | Rattle | Crate | End-to-end | 0 | MIT | Flattened-JWS checking and signing for ACME with ML-DSA-65 keys: the verdict is computed on exactly the bytes received, never a re-encoding, and refusals follow a fixed order. Includes a size-bounded JSON reader, strict base64url, PEM and key thumbprints, with signatures cross-checked against OpenSSL. |
| [rattle-mldsa](https://github.com/mikekelly/rattle-mldsa) | Rattle | Crate | End-to-end | 0 | MIT | ML-DSA in its 65 and 87 parameter sets, ported from libcrux-ml-dsa's portable code: panic-free, with arithmetic, rounding and the public-key and signature codecs verified against an AnTT model of FIPS 204; signatures match OpenSSL 3.5 byte for byte, hedged ones included. |
| [rattle-mlkem](https://github.com/mikekelly/rattle-mlkem) | Rattle | Crate | End-to-end | 0 | MIT | The ML-KEM-768 and -1024 parameter sets from SymCrypt's Lean-verified Rust: total except SampleNTT and its callers, with 28 NTT, sampling, codec and arithmetic kernels proved against a FIPS 203 twin; whole operations checked on ACVP, Wycheproof, CCTV and OpenSSL. |
| [rattle-noise](https://github.com/safdafang/rattle-noise) | Rattle | Crate | End-to-end | 0 | Apache-2.0 | Five-crate Noise Protocol Framework (rev. 34) workspace over rattle-crypto covering 14 interactive and PSK patterns plus X25519 + ML-KEM-768 hybrid PQNoise, with AnTT proofs for 64-bit nonce monotonicity, FSM turn safety, split/rekey zeroization, 28 cacophony test vectors, and OpenSSL 3 differential testing. |
| [rattle-p384](https://github.com/mikekelly/rattle-p384) | Rattle | Crate | End-to-end | 0 | MIT | Key agreement and SHA-384 signatures on P-384, using fiat-crypto's fields and AUCurves' complete RCB formulas, with RFC 6979 nonces and strict DER. Proved against a projective spec, and against affine FIPS 186-5/SEC 1 specs under named group-law hypotheses. |
| [rattle-pki](https://github.com/mikekelly/rattle-pki) | Rattle | Crate | End-to-end | 0 | MIT | X.509 for a two-tier ML-DSA test PKI: exact DER decoding, two-certificate chain checks, CSR verification and leaf, intermediate and root issuance, where the issuing key is provably bound to its issuer. Chains it makes pass openssl verify in strict mode. |
| [rattle-secp384r1mlkem1024](https://github.com/mikekelly/rattle-secp384r1mlkem1024) | Rattle | Crate | End-to-end | 0 | MIT | TLS 1.3 hybrid group SecP384r1MLKEM1024 (RFC 10024, 0x11ED) composed from rattle-p384 and rattle-mlkem: layout, P-384 halves, outcomes and alerts proved, ML-KEM-1024 halves tested, with OpenSSL EVP interop. |
| [rattle-sha2](https://github.com/mikekelly/rattle-sha2) | Rattle | Crate | End-to-end | 0 | MIT | HACL*'s SHA-2 family and its HMACs, ported via libcrux: the 256-bit hash as a single call bounded at 2^61-1 bytes, and the 384- and 512-bit hashes in single-call, incremental and keyed forms, each verified against an AnTT transcription of the F* model whose message schedule is shown to be FIPS 180-4's. |
| [rattle-sha256sum](https://github.com/quantumkets385/rattle-sha256sum) | Rattle | App | End-to-end | 0 | none | Zero-unsafe, sha256sum-compatible FIPS 180-4 digest utility written in Rattle and compiled with whole-program O3 into a compact static-PIE Linux executable. |
| [rattle-sha3](https://github.com/mikekelly/rattle-sha3) | Rattle | Crate | End-to-end | 0 | MIT | SHA3-224/256/384/512 and SHAKE128/256 ported from SymCrypt's Lean-verified Rust. Keccak-f, the streaming sponge and all six one-shots carry AnTT contracts tying them to a FIPS 202 twin; checked on NIST vectors and against hashlib. |
| [rattle-tls](https://github.com/mikekelly/rattle-tls) | Rattle | Crate | End-to-end | 0 | MIT | Sans-IO TLS 1.3 peers fixed to a single hybrid-PQ suite: AES-256-GCM records and the key schedule are verified, the handshake acceptance rules match a specification table, and client completion carries proved facts about the chain and transcript. Talks to openssl s_client and s_server. |
| [rattle-tls](https://github.com/safdafang/rattle-tls) | Rattle | Crate | End-to-end | 0 | Apache-2.0 | TLS 1.3 protocol stack for both peers, built on rattle-crypto and rattle-x509 without sockets, clocks or heap. AnTT proofs cover nonce uniqueness, downgrade rejection, authentication before application data and key wiping, and CI tests it live against OpenSSL 3 with X25519 and X25519MLKEM768. |
| [rattle-x25519](https://github.com/mikekelly/rattle-x25519) | Rattle | Crate | End-to-end | 0 | MIT | X25519 ported from HACL*'s Curve25519_51 (via libcrux), shown for every input to match AnTT transcriptions of both HACL*'s F* spec and the RFC 7748 ladder; tested with RFC, Wycheproof and ACVP vectors and against OpenSSL. |
| [rattle-x25519mlkem768](https://github.com/mikekelly/rattle-x25519mlkem768) | Rattle | Crate | End-to-end | 0 | MIT | TLS 1.3 hybrid group X25519MLKEM768 (RFC 10024, 0x11EC) built on rattle-mlkem and rattle-x25519. Share and secret layout, X25519 halves, outcomes and alerts are proved; the ML-KEM halves are tested, including OpenSSL EVP interop. |
| [rattle-x509](https://github.com/safdafang/rattle-x509) | Rattle | Crate | End-to-end | 0 | Apache-2.0 | Four-crate X.509 v3 certificate parser and Ed25519 chain validator built on rattle-crypto with strict ITU-T X.690 DER decoding, AnTT proofs for cursor advancement, MAX_DER_DEPTH = 32, canonical DER lengths, fail-closed verification, O3 benchmarks, and OpenSSL 3 differential testing. |
| [sidewinder](https://github.com/oddurs/sidewinder) | Rattle | Crate | End-to-end | 0 | MIT | Zero-panic, total RFC 8439 ChaCha20 stream cipher crates (scalar and x86-64 AVX2) proved functionally equivalent to a pure AnTT spec with checked test vectors. |

## Networking and web

_Sockets, HTTP clients and servers, web frameworks, URLs and network protocols._

| Project | Ecosystem | Kind | Verification | Stars | License | Description |
|---|---|---|---|---:|---|---|
| [rattly](https://github.com/boracomet/rattly) | Rattle | Crate | Unproved | 27 | Apache-2.0 | Gin-inspired HTTP web framework in Rattle's Rust dialect using only std, providing URL routing, request middleware, JSON encoding, HTML templates, cookies, JWT auth and role-based access control (currently proved = False). |
| [lector](https://github.com/olivetty/lector) | Rattle | App | Partial | 1 | AGPL-3.0 | Single-binary HTML-to-Markdown fetcher built in Rattle with its own pure-Rattle TLS 1.3 stack (no OpenSSL or C), stripping hidden page text while proving memory safety. |
| [akashi](https://github.com/relationalproof/akashi) | Rattle | Crate | End-to-end | 0 | none | Hono-style HTTP web framework built around a compressed binary radix router proved in AnTT to match linear registration-order dispatch. |
| [fang (web framework)](https://github.com/grandimam/fang) | Rattle | Crate | Partial | 0 | MIT | Flask-inspired HTTP web framework pairing a formally verified core crate (request parsing, route matching and response serialization) with AnTT specifications. |
| [kurokeep-rattle](https://github.com/greglum/kurokeep-rattle) | Rattle | App | End-to-end | 0 | other | Pre-alpha rebuild of the Kurokeep internal AI gateway in Rattle covering LLM routing, virtual grant keys, spend ledgers and guardrails with sixty-seven AnTT proof files. |
| [ratgnix](https://github.com/mikolalysenko/ratgnix) | Rattle | App | End-to-end | 0 | none | Nginx-compatible reverse proxy and load balancer written across sixty-three Rattle files supporting HTTP/1.1, HTTP/2, HTTP/3, QUIC and TLS with panic-freedom proofs. |
| [rattle-dns](https://github.com/safdafang/rattle-dns) | Rattle | Crate | End-to-end | 0 | Apache-2.0 | Modular DNS packet codec workspace in Rattle covering RFC 1035, AAAA, SRV, and EDNS0 on fixed slices, with AnTT proofs ruling out compression pointer loops, enforcing 63/255-byte limits, header/name/question round-trip theorems, O3 benchmarks, and CVE fuzzing. |
| [rattle-http1](https://github.com/mikekelly/rattle-http1) | Rattle | Crate | End-to-end | 0 | MIT | A strict, size-limited HTTP/1.1 parser and serializer with event-driven client and server state machines, each step equal to an RFC 9112 model. Theorems cover partition stability, suffix preservation and that refused input is never dispatched; tested over hundreds of thousands of byte splits of its fixtures. |
| [RattleWire](https://github.com/relationalproof/RattleWire) | Rattle | Crate | With axioms | 0 | none | Modular HTTP/1.1 and WebSocket server stack separating protocol logic (wire-core, wire-server) from native epoll or hosted io_uring event loops. |
| [venom](https://github.com/chalfel/venom) | Rattle | Crate | End-to-end | 0 | Apache-2.0 | Throughput-oriented HTTP/1.1 server crate built on epoll, SO_REUSEPORT and zero-copy request parsing with full memory-safety verification. |

## Databases and storage

_Database engines, drivers, storage layers and query processors._

| Project | Ecosystem | Kind | Verification | Stars | License | Description |
|---|---|---|---|---:|---|---|
| [fang](https://github.com/chalfel/fang) | Rattle | Crate | End-to-end | 0 | Apache-2.0 | Zero-dependency PostgreSQL wire protocol v3 driver implementing SCRAM-SHA-256 authentication, prepared statements and pipelining with memory-safety proofs. |
| [qedb](https://github.com/relationalproof/qedb) | Rattle | App | End-to-end | 0 | none | Embedded and CLI SQL database engine combining a B+ tree, write-ahead log and snapshot isolation with machine-checked contracts on core storage invariants. |
| [ratdis](https://github.com/mikolalysenko/ratdis) | Rattle | App | End-to-end | 0 | none | Redis-compatible string cache supporting RESP2/RESP3, 16,384 hash slots sharded across up to 64 owners, disk journaling and three-voter durability with thirty-four AnTT proof files. |
| [RattleKV](https://github.com/relationalproof/RattleKV) | Rattle | App | End-to-end | 0 | none | In-memory key-value server implementing a Redis RESP2 subset (strings, hashes, sets, lists) over a Linux event loop with AnTT-proved storage operations and Redis 7.2 differential tests. |

## Compression and archives

_DEFLATE, zlib, zstd, tar, zip and other verified codecs or archive formats._

| Project | Ecosystem | Kind | Verification | Stars | License | Description |
|---|---|---|---|---:|---|---|
| [coilmend](https://github.com/iluebbe/coilmend) | Rattle | Crate | End-to-end | 0 | Apache-2.0 | Byte-oriented Reed-Solomon error-correcting code crate with eighteen AnTT proof files guaranteeing error detection and recovery up to the code's capacity. |
| [rattle-lz4](https://github.com/safdafang/rattle-lz4) | Rattle | Crate | End-to-end | 0 | Apache-2.0 | Zero-allocation LZ4 workspace in Rattle covering XXH32, LZ4 Block with overlapping RLE copy, and Frame Format v1.6.4, with AnTT proofs for decompression-bomb bounds, overflow-free size bounds, literal round-trip soundness, O3 benchmarks, and liblz4 differential fuzzing. |

## Encoding and serialization

_Data formats such as JSON, CBOR, binary layouts, ABI encoders and bit packing._

| Project | Ecosystem | Kind | Verification | Stars | License | Description |
|---|---|---|---|---:|---|---|
| [rattle-json](https://github.com/Zdgsd/rattle-json) | Rattle | Crate | End-to-end | 1 | Apache-2.0 | JSON parser and serializer crate packaged as the first library for the rattle-pm prototype (currently built with proved = False while proofs are being added). |
| [coilback](https://github.com/iluebbe/coilback) | Rattle | Crate | End-to-end | 0 | Apache-2.0 | Verified RFC 4648 Hex and Base64 encoder/decoder library and CLI carrying AnTT contracts proving exact encode-then-decode round-trip identity. |
| [coilcsv](https://github.com/iluebbe/coilcsv) | Rattle | Crate | End-to-end | 0 | Apache-2.0 | Formally verified RFC 4180 CSV parser and serializer with custom delimiters, proving that parsing serialized records recovers the original table. |
| [coilson](https://github.com/iluebbe/coilson) | Rattle | Crate | End-to-end | 0 | Apache-2.0 | Formally verified RFC 8259 JSON reader and writer preserving exact decimal digit strings, backed by twenty-two AnTT specification and proof files. |
| [parquet-rt](https://github.com/relationalproof/parquet-rt) | Rattle | Crate | End-to-end | 0 | none | In-memory Apache Parquet reader and writer for x86-64 Linux exposing typed and physical column APIs with checked contracts, arrow-rs benchmarks and interop tests. |
| [rason](https://github.com/relationalproof/rason) | Rattle | Crate | End-to-end | 0 | none | JSON codec library supporting zero-copy borrowed strings, struct derive decoding and exact numeric spelling preservation with AnTT proofs on core parsing routines. |
| [rattlebones](https://github.com/bionicles/rattlebones) | Rattle | Crate | End-to-end | 0 | Apache-2.0 | Foundational utility crate collection providing semver parsing, pseudo-random number generation and JSON handling in Rattle's Rust dialect via Bazel. |

## Text and parsing

_Parsers, lexers, string utilities, templates and text formats._

| Project | Ecosystem | Kind | Verification | Stars | License | Description |
|---|---|---|---|---:|---|---|
| [rjaq](https://github.com/Constantine3/rjaq) | Rattle | App | End-to-end | 1 | none | Standalone command-line interpreter for the jaq JSON filter language implemented across plain Rattle modules with no Rust runtime dependency. |
| [coildiff](https://github.com/iluebbe/coildiff) | Rattle | Crate | End-to-end | 0 | Apache-2.0 | Generic minimal edit-script diff library for arbitrary comparable slices, verified in AnTT both for script validity and strict minimality. |
| [coilregex](https://github.com/iluebbe/coilregex) | Rattle | Crate | End-to-end | 0 | Apache-2.0 | Regular expression matcher written in plain Rattle with eighteen AnTT specification and proof modules proving leftmost-longest match semantics. |
| [php-parser-in-rattle](https://github.com/TomasVotruba/php-parser-in-rattle) | Rattle | App | Partial | 0 | none | Experimental PHP parser and AST dumper ported from php-parser-in-rust into Rattle's Rust dialect with proved and unproved Bazel binary targets. |
| [rattle-hangul](https://github.com/kmsk99/rattle-hangul) | Rattle | Crate | End-to-end | 0 | MIT | Complete verified port of toss/es-hangul covering Hangul jamo assembly, choseong search, particle selection, pronunciation rules and romanization across thirty-six AnTT proofs. |
| [rjq](https://github.com/AnshulDesai/rjq) | Rattle | App | End-to-end | 0 | MIT | Drop-in replacement for jq 1.8 written in Rattle's Rust dialect for compiler-proved memory safety while remaining compatible with stock rustc and passing jq's upstream test suite. |
| [textcheck](https://github.com/saromanov/textcheck) | Rattle | App | End-to-end | 0 | none | Constant-memory streaming UTF-8 validator and line-ending counter with verified state-transition contracts, benchmarked against identical Rust and Go implementations. |

## Math and science

_Numerics, ODE solvers, floating-point bounds, linear algebra and scientific computing._

| Project | Ecosystem | Kind | Verification | Stars | License | Description |
|---|---|---|---|---:|---|---|
| [OpenSciLang](https://github.com/Ephemeral6/OpenSciLang) | Rattle + AnTT | Tool | N/A | 4 | Apache-2.0 | Interactive framework combining Rattle, AnTT and Python replay tooling to formalize scientific claims and search for counterexamples in the browser or offline. |
| [llm.rattle](https://github.com/bruce3401/llm.rattle) | Rattle | App | Partial | 2 | Apache-2.0 | Compact Llama inference runner for llama2.c float and quantized checkpoints written without unsafe blocks, combining full memory-safety verification with a formally proved AVX-512 INT8 VNNI dot-product kernel. |
| [sattle](https://github.com/ozanerdem/sattle) | Rattle | App | Partial | 2 | MIT | Programmable SAT solver written in Rattle separating core solving techniques from composable search strategies inspired by Tactix (currently proved = False). |
| [rattle-ode](https://github.com/vicgalle/rattle-ode) | Rattle + AnTT | Crate | End-to-end | 1 | none | Ordinary differential equation stepper crates in Rattle paired with sixty-seven AnTT modules establishing numerical error bounds and accuracy theorems for floating-point integration. |
| [rattleR](https://github.com/oryxonchain/rattleR) | Rattle | Crate | End-to-end | 1 | none | Subset of R statistical calculations ported into Rattle, validated against GNU R output and paired with a formal proof for computing a sample mean. |
| [coilroute](https://github.com/iluebbe/coilroute) | Rattle | Crate | End-to-end | 0 | Apache-2.0 | Weighted directed graph shortest-path crate proving both path validity and global cost optimality in AnTT. |
| [fireworks (CertHead)](https://github.com/Ungter/fireworks) | Rattle + AnTT | Crate | End-to-end | 0 | none | Certified quantized greedy-decoding proxy (CertHead) pairing a Rattle crate with AnTT IEEE-754 proofs guaranteeing that INT6 screening preserves the winning argmax token. |
| [rattle-rng](https://github.com/ngomes82/rattle-rng) | Rattle | Crate | End-to-end | 0 | none | Parallel-friendly SplitMix32 and SplitMix64 pseudorandom number crate supporting O(1) indexed seeks and lock-free distributed sampling with verified AnTT math. |
| [swmm5-xsect-rattle](https://github.com/SWMMBobSWMM6/swmm5-xsect-rattle) | Rattle + AnTT | Crate | End-to-end | 0 | MIT | Port of EPA SWMM 5.2.4 circular conduit cross-section geometry routines to Rattle with AnTT specifications checked bit-for-bit against EPA's reference C implementation. |

## Graphics, audio and media

_Ray tracers, rendering, motion graphics, image or audio codecs and games._

| Project | Ecosystem | Kind | Verification | Stars | License | Description |
|---|---|---|---|---:|---|---|
| [bob](https://github.com/Bndrwe/bob) | Rattle | App | Partial | 2686 | MIT | Single-binary 3D solid modeling, lighting and physically based path-tracing engine in plain Rattle with contract-checked closed-solid geometry and GLB/STL/OBJ export. |
| [andrewframes](https://github.com/Bndrwe/andrewframes) | Rattle | App | Unproved | 202 | none | Declarative text-to-video motion graphics renderer written in Rattle, compiling to a compact static executable with no browser or Node runtime required. |
| [lanternwold](https://github.com/mikamika06/lanternwold) | Rattle | App | End-to-end | 5 | Apache-2.0 | Terminal and browser 3D voxel sandbox authored in Rattle's Rust dialect, passing full memory-safety proof verdicts with frame-identical output to rustc. |
| [coiltile](https://github.com/iluebbe/coiltile) | Rattle | Crate | End-to-end | 0 | Apache-2.0 | ISO/IEC 18004 QR code encoder and SVG CLI built atop coilmend with forty AnTT proof files proving that decoding recovers the encoded payload. |
| [evenstep](https://github.com/ngomes82/evenstep) | Rattle | Crate | End-to-end | 0 | none | Headless 60 Hz deterministic 2D rigid-body physics crate featuring dynamic AABB broad-phase trees and CSV replay traces for cross-target verification. |
| [pocket-snake](https://github.com/Ticklect/pocket-snake) | Rattle | App | Partial | 0 | none | Self-contained 84 KB browser handheld Snake game whose gameplay logic targets both Rattle's Rust dialect for native memory-safety checks and WebAssembly via rustc. |
| [rattle-png](https://github.com/image-rt/rattle-png) | Rattle | Crate | End-to-end | 0 | none | RGB8 and RGBA8 PNG encoder/decoder library and CLI built on Rattle's verified zlib, proving reversibility of all five scanline filters including 16-lane SIMD Paeth and CRC-32. |
| [rattle-wasm (ray tracer port)](https://github.com/justbecauselabs/rattle-wasm) | Rattle | Learning | N/A | 0 | Apache-2.0 | Browser showcase translating eight modules of upstream Rattle's verified path tracer to WebAssembly with pixel-by-pixel traversal checks and interactive benchmarks. |
| [termforge-rattle](https://github.com/KakiGit/termforge-rattle) | Rattle | App | Memory-safe | 0 | MIT | Single-file software 3D rasterizer demo in Rattle's Rust dialect rendering a rotating low-poly crystal directly in terminal half-block cells at a fixed timestep. |
| [termpire-rattle](https://github.com/KakiGit/termpire-rattle) | Rattle | App | Memory-safe | 0 | MIT | Terminal bullet-heaven survivor game written in pure Rattle with procedural gear depots, keyboard and mouse steering and auto-attacking combat loops. |

## OS, kernels and system

_Kernels, drivers, Linux syscall wrappers, filesystems, allocators and process tooling._

| Project | Ecosystem | Kind | Verification | Stars | License | Description |
|---|---|---|---|---:|---|---|
| [ratio](https://github.com/xuckless/ratio) | Rattle | Binding | Partial | 2 | Apache-2.0 | Work-stealing stackless async I/O runtime over Linux io_uring with a minimal C syscall driver isolated in sys/, structured for staged formal verification. |
| [Rattle Ronin (fork)](https://github.com/orbitalronin94/rattle) | Rattle | Fork | N/A | 1 | Apache-2.0 | Fork of anthropics/rattle building a reproducible Alpine-based UEFI Linux distribution and signed core APK tooling around Rattle binaries. |
| [coil](https://github.com/chalfel/coil) | Rattle | Crate | End-to-end | 0 | Apache-2.0 | Thread-per-core asynchronous runtime library for Rattle featuring an epoll reactor, tasks, timers, channels and TCP streams with compiler-checked memory safety. |
| [coildate](https://github.com/iluebbe/coildate) | Rattle | Crate | End-to-end | 0 | Apache-2.0 | Proved Gregorian calendar date arithmetic, weekday lookup and ISO formatting crate with exact AnTT functional specifications. |
| [ratterm](https://github.com/KakiGit/ratterm) | Rattle | Crate | Unproved | 0 | MIT | Single-file, zero-dependency terminal I/O library inspired by crossterm offering RAII raw mode, alternate screens, 24-bit color styling, mouse capture and synchronized updates. |
| [rattle-args](https://github.com/freakynit/rattle-args) | Rattle | Crate | Memory-safe | 0 | MIT | Zero-dependency command-line argument parsing crate in Rattle's Rust dialect handling short flags, grouped options, long key-value pairs and positional arguments. |

## Domain-specific

_Libraries for a specific domain such as finance, market making, blockchains or hardware._

| Project | Ecosystem | Kind | Verification | Stars | License | Description |
|---|---|---|---|---:|---|---|
| [Rattle-Solana-Client](https://github.com/RattleSolana/Rattle-Solana-Client) | Rattle | App | Memory-safe | 5 | Apache-2.0 | Experimental Solana validator client library written across more than two hundred plain Rattle source modules targeting verified machine-code builds. |
| [rattle-mm](https://github.com/bruce3401/rattle-mm) | Rattle + AnTT | Proof lib | End-to-end | 2 | Apache-2.0 | Market-making and order-book microstructure research kernels comparing fixed-spread and GLFT quoting, accompanied by AnTT proofs of core integer identities. |
| [Diamondback](https://github.com/MacHatter1/rattle-queue) | Rattle + AnTT | Crate | End-to-end | 1 | MIT | An in-memory queue for dispatching work under time-limited leases. Each retry gets a distinct receipt so an earlier attempt cannot mark the new one complete. |
| [rattle-alu](https://github.com/innovisora-ai/rattle-alu) | Rattle | Tool | N/A | 1 | Apache-2.0 | Hardware compilation demo translating an 8-bit Rattle ALU from reference MIR into Google XLS IR and combinational Verilog with Verilator, Yosys and SAT equivalence checks. |
| [rattle-amm](https://github.com/dalangdalang934/rattle-amm) | Rattle | Crate | End-to-end | 0 | MIT | Offline 8-decimal fixed-point constant-product AMM library and CLI computing swaps, mints and burns with AnTT contracts on reserve-product monotonicity. |
| [rattle-beancount](https://github.com/apenugon/rattle-beancount) | Rattle | Crate | End-to-end | 0 | Apache-2.0 | Plain-text accounting and lot-booking crate implementing the Beancount core in Rattle while delegating exact monetary arithmetic and ledger checks to verified rattle-fin primitives. |
| [rattle-candles](https://github.com/dalangdalang934/rattle-candles) | Rattle | Crate | End-to-end | 0 | MIT | Fixed-point OHLCV candlestick aggregator turning ordered trade streams into epoch-aligned time buckets with AnTT boundary contracts and no synthetic empty bars. |
| [rattle-cycles](https://github.com/dalangdalang934/rattle-cycles) | Rattle | Crate | End-to-end | 0 | MIT | Deterministic flat-to-flat position lifecycle reconstructor splitting zero-crossing flip orders into separate accounting cycles without fixed-point rounding drift. |
| [rattle-dinero](https://github.com/apenugon/rattle-dinero) | Rattle | Crate | End-to-end | 0 | Apache-2.0 | Monetary arithmetic library mirroring the Dinero.js v2 API on top of rattle-fin, eliminating rounding and overflow flaws with machine-checked AnTT contracts. |
| [rattle-economy](https://github.com/asdat-games/rattle-economy) | Rattle | Crate | End-to-end | 0 | Apache-2.0 | Minimal crafting and trading state machine in Rattle enforcing coin and material conservation across crafting, selling and dismantling transitions. |
| [rattle-fin](https://github.com/apenugon/rattle-fin) | Rattle | Crate | End-to-end | 0 | Apache-2.0 | Foundational suite of verified financial crates covering 128-bit monetary math, penny-preserving allocation, double-entry ledgers, lot booking and debt settlement with zero axioms. |
| [rattle-finance](https://github.com/dalangdalang934/rattle-finance) | Rattle | Crate | End-to-end | 0 | MIT | Twelve-command offline fixed-point library for spot cost basis, net P&L, break-even prices, DCA schedules, moving averages and drawdown calculations. |
| [rattle-funding](https://github.com/dalangdalang934/rattle-funding) | Rattle | Crate | End-to-end | 0 | MIT | Fixed-point calculator for perpetual premium indices, eight-hour funding rates and annualized futures basis with AnTT contracts on signed clamping. |
| [rattle-fx](https://github.com/dalangdalang934/rattle-fx) | Rattle | Crate | End-to-end | 0 | MIT | Offline foreign-exchange triangulation, spread decomposition in basis points and leveraged margin library using 8-decimal integer ticks and widened u128 arithmetic. |
| [rattle-grid](https://github.com/dalangdalang934/rattle-grid) | Rattle | Crate | End-to-end | 0 | MIT | Arithmetic and geometric grid order planner computing price levels, maker fee budgets and per-order allocation with AnTT contracts for strictly increasing tick spacing. |
| [rattle-ledger](https://github.com/asdat/rattle-ledger) | Rattle | Crate | End-to-end | 0 | Apache-2.0 | Two-account payment and refund state-transition kernel verifying that cumulative refunds never exceed the original payment amount. |
| [rattle-orderbook](https://github.com/dalangdalang934/rattle-orderbook) | Rattle | Crate | End-to-end | 0 | MIT | Static order-book depth simulator computing partial fills, volume-weighted average price, notional totals and basis-point slippage with AnTT quantity contracts. |
| [rattle-perps](https://github.com/dalangdalang934/rattle-perps) | Rattle | Crate | End-to-end | 0 | MIT | Offline fixed-point isolated and cross-margin calculator for linear perpetual futures computing maintenance margin, ROE and liquidation prices with AnTT arithmetic contracts. |
| [rattle-risk](https://github.com/dalangdalang934/rattle-risk) | Rattle | Crate | End-to-end | 0 | MIT | Fixed-point risk management crate implementing stop-loss sizing, R-multiple expectancy and capped fractional Kelly allocation with equity-bound contracts. |
| [rattle-spliit](https://github.com/apenugon/rattle-spliit) | Rattle | Crate | End-to-end | 0 | Apache-2.0 | Verified group expense splitting and reimbursement calculation crate modeled on Spliit and built directly over rattle-fin's allocation and settlement modules. |
| [rattle-vpvr](https://github.com/dalangdalang934/rattle-vpvr) | Rattle | Crate | End-to-end | 0 | MIT | Fixed-point Volume Profile Visible Range calculator bucketing OHLCV bars to identify the Point of Control and 70% value area without floating-point drift. |
| [rattlesnake (virtual list)](https://github.com/AsyncFuncAI/rattlesnake) | Rattle | Crate | End-to-end | 0 | other | Port of MyGo's fixed-height virtual list viewport calculation kernel into a Rattle library crate with independent regression tests. |

## Toolchains, builds and packaging

_Prebuilt toolchains, Docker images, GitHub Actions, Bazel rules and package helpers._

| Project | Ecosystem | Kind | Verification | Stars | License | Description |
|---|---|---|---|---:|---|---|
| [rattle-toolchain](https://github.com/rattle-tools/rattle-toolchain) | Rattle + AnTT | Tool | N/A | 5 | Apache-2.0 | Community binary distribution of the bootstrapped Rattle compiler and Bazel integration with SHA-256 checksums, Dockerfiles and examples to bypass the multi-hour bootstrap. |
| [setup-rattle](https://github.com/rattle-tools/setup-rattle) | Rattle | Tool | N/A | 5 | Apache-2.0 | Composite GitHub Action that downloads a checksum-verified precompiled Rattle toolchain and matching Bazel binary on Ubuntu runners and wires --override_module automatically. |
| [rattle-prebuilt](https://github.com/Decryptu/rattle-prebuilt) | Rattle | Tool | N/A | 3 | Apache-2.0 | Unofficial pre-bootstrapped x86-64 Linux archive of Anthropic's Rattle compiler and source tree distributed as a single zstd tarball to skip the multi-hour bootstrap. |
| [rattle-workshop](https://github.com/pete-builds/rattle-workshop) | Rattle + AnTT | Learning | N/A | 3 | Apache-2.0 | Reproducible Docker container recipe and troubleshooting notes for bootstrapping the upstream Rattle compiler once and iterating on verified crates such as base64. |
| [rattleup](https://github.com/mikamika06/rattleup) | Rattle + AnTT | Tool | N/A | 3 | Apache-2.0 | Prebuilt x86-64 Linux toolchain releases, shell installer and Docker image for Rattle and AnTT allowing instant setup without a multi-hour local bootstrap. |
| [rattle-doctor](https://github.com/Zdgsd/rattle-doctor) | Rattle | Tool | N/A | 2 | Apache-2.0 | Zero-dependency read-only Bash preflight script checking CPU AVX2 flags, RAM, Bash version and WSL2 host readiness before starting a Rattle bootstrap. |
| [rattle-pm](https://github.com/Zdgsd/rattle-pm) | Rattle | Tool | N/A | 2 | Apache-2.0 | Lockfile-first prototype package manager for Rattle scaffolding crates, fetching git dependencies by tag and exposing local store paths for Bazel. |
| [rattle-toolchain (ngomes82)](https://github.com/ngomes82/rattle-toolchain) | Rattle + AnTT | Tool | N/A | 2 | none | Ubuntu 24.04 Docker recipe and proof-smoke workflow for building and packaging pinned Rattle and AnTT toolchains on Linux amd64. |
| [rules_rattle](https://github.com/TraceMachina/rules_rattle) | Rattle | Tool | Unproved | 1 | none | Bazel 9 Starlark ruleset wrapping upstream Rattle crate, proof and FFI rules while adding interface-check, MIR collection and executable output-test targets. |
| [@zeroae/antt](https://github.com/zeroae/antt) | AnTT | Tool | N/A | 0 | Apache-2.0 | Unofficial npm distribution bundling precompiled AnTT checker, formatter and language server binaries along with the AnTT standard library and documentation. |
| [hiss](https://github.com/mikamika06/hiss) | Rattle | Tool | N/A | 0 | Apache-2.0 | Cargo-like standalone build driver for Rattle projects that invokes the compiler and proof verdict steps without needing Bazel, verified against Bazel outputs on x86-64 Linux. |
| [rattle (pmarreck Nix fork)](https://github.com/pmarreck/rattle) | Rattle + AnTT | Fork | N/A | 0 | Apache-2.0 | Research fork adding a Nix-based bootstrap pipeline, stage-by-stage determinism reports and a verified byte codec experiment on x86-64 Linux. |
| [rattle-scales](https://github.com/adamm285-dev/rattle-scales) | Rattle + AnTT | Tool | N/A | 0 | Apache-2.0 | Standalone workspace driver and contract auditor built in Rattle with a zero-axiom proved planner, static-pie ELF64 checks, lockfile hash continuity, and whole-body mutation testing. |
| [setup-rattle (CS21B043)](https://github.com/CS21B043/setup-rattle) | Rattle | Tool | N/A | 0 | Apache-2.0 | GitHub Action downloading a hash-verified, reproducibly bootstrapped Rattle binary onto Linux x86-64 CI machines so workflows can run upstream Bazel proof builds. |

## Editor support

_Syntax highlighters, tree-sitter grammars, VS Code or Sublime plugins and LSP clients._

| Project | Ecosystem | Kind | Verification | Stars | License | Description |
|---|---|---|---|---:|---|---|
| [sublime-rattle](https://github.com/aahmed-se/sublime-rattle) | Rattle + AnTT | Editor | N/A | 1 | none | Sublime Text 4 syntax package extending the built-in Rust grammar to highlight .rt sources alongside embedded AnTT contract blocks without needing a compiler. |
| [antt-vscode](https://github.com/zwade/antt-vscode) | AnTT | Editor | N/A | 0 | other | Visual Studio Code language extension providing syntax support for standalone .antt proof assistant files. |
| [rattle-editors](https://github.com/christopherkarani/rattle-editors) | Rattle + AnTT | Editor | N/A | 0 | MIT | Multi-editor support suite shipping a tree-sitter grammar for .rt files alongside VS Code, Neovim and Helix configurations that properly highlight embedded AnTT inside contracts. |
| [rattlekit](https://github.com/ohernandezdev/rattlekit) | Rattle + AnTT | Editor | N/A | 0 | Apache-2.0 | Multi-editor tooling bundle providing the rattle-ls language server (reporting open compiler proof goals inline), a static linter and integrations for major editors including VS Code, Neovim, Zed, Helix, JetBrains and Emacs. |
| [tree-sitter-antt](https://github.com/edom-editor/tree-sitter-antt) | AnTT | Editor | N/A | 0 | Apache-2.0 | Packaged distribution of upstream AnTT's tree-sitter grammar with pre-generated C parser sources and a Rust crate binding for embedding in editors. |

## Agent tooling and skills

_Skills, porting workflows and verification harnesses built for coding agents working in Rattle or AnTT._

| Project | Ecosystem | Kind | Verification | Stars | License | Description |
|---|---|---|---|---:|---|---|
| [rattle-anything](https://github.com/fatihuzuntas/rattle-anything) | Rattle + AnTT | Tool | N/A | 42 | MIT | Workflow and toolkit for incrementally porting existing codebases into Rattle, differentially checking behavior against the original and proving contracts. |
| [proofloop](https://github.com/vpetreski/proofloop) | AnTT | Tool | N/A | 0 | Apache-2.0 | Spec-first coding workflow and seventy-file AnTT proof corpus where humans review concise specifications while agents iterate until the AnTT kernel accepts the proof. |
| [rattle (Ralpberry-Labs fork)](https://github.com/Ralpberry-Labs/rattle) | Rattle + AnTT | Fork | N/A | 0 | Apache-2.0 | Fork of anthropics/rattle bundling an extras suite: a VS Code syntax extension for .rt files, an MCP proving-loop server for agents and a stale AnTT cache checker. |
| [rattle-skill](https://github.com/gizmax/rattle-skill) | Rattle + AnTT | Tool | N/A | 0 | none | Reusable agent skill bundle, reference guides and project generator helping Claude Code and Codex author Rattle crates and discharge AnTT proof obligations. |
| [sandcastle-verified-router](https://github.com/gizmax/sandcastle-verified-router) | Rattle + AnTT | Crate | End-to-end | 0 | Apache-2.0 | Cost-bounded LLM routing policy library expressing budget exhaustion rules as six Rattle contracts alongside offline shadow replay checks. |
| [stellarfirm-rattle-lab](https://github.com/astrocodelp/stellarfirm-rattle-lab) | Rattle + AnTT | Tool | N/A | 0 | Apache-2.0 | Collection of reproducible AnTT benchmarks, agent utilities and fork-friendly patch series with reproduction scripts for working around upstream Rattle issues. |

## Applications

_Standalone programs written in Rattle: CLIs, servers, renderers, engines and simulations._

| Project | Ecosystem | Kind | Verification | Stars | License | Description |
|---|---|---|---|---:|---|---|
| [ranotion](https://github.com/nwnuyhs/ranotion) | Rattle | App | Memory-safe | 1 | Apache-2.0 | Block-based personal notes application featuring a slash-command editor and a backend service compiled in Rattle's Rust dialect. |
| [io](https://github.com/AsyncFuncAI/io) | Rattle | App | End-to-end | 0 | MIT | Partial port of the oi coding agent's core routines into Rattle with differential tests and performance measurements against the upstream implementation. |
| [rattle-automata](https://github.com/aarondcarr/rattle-automata) | Rattle | App | End-to-end | 0 | Apache-2.0 | Two verified Rattle executables: a rule-proved cellular automaton and a tiny stack-machine compiler proved to match its source semantics, with an unofficial prebuilt Linux compiler attached as a release. |
| [rattle-cat](https://github.com/mikekelly/rattle-cat) | Rattle | App | End-to-end | 0 | MIT | A throwaway ACME certificate authority and enrolment client built on the author's PQ crypto, PKI, JOSE and TLS crates. It issues an ML-DSA-65 certificate over PQ TLS; a launcher reruns issuance, policy-denial and lost-reply scenarios and accepts a run only if its evidence matches the published claims. |
| [rattlebrain](https://github.com/rattlebarbor/rattlebrain) | Rattle | App | End-to-end | 0 | MIT | Spiking neural network simulation of 7,424 leaky integrate-and-fire neurons written in Rattle's Rust dialect and compiled with O3 for paper-trading experiments. |
| [rattledex](https://github.com/Decryptu/rattledex) | Rattle | App | Partial | 0 | MIT | Terminal Pokemon sprite viewer ported from zigdex and goosedex into Rattle, compiled as a verified O3 executable with byte-identical rendering output. |

## Benchmarks

_Performance comparisons and proof-checking arenas for Rattle and AnTT._

| Project | Ecosystem | Kind | Verification | Stars | License | Description |
|---|---|---|---|---:|---|---|
| [rattle-coffee-bench](https://github.com/doxa-labs/rattle-coffee-bench) | Rattle | Learning | N/A | 1 | Apache-2.0 | Empirical benchmark notes, scripts and raw measurements for a bootstrapped Rattle compiler, documenting both wins and regressions openly. |
| [gjc-rattle](https://github.com/yazzang-homelab/gjc-rattle) | Rattle | Crate | Partial | 0 | MIT | Verified AVX2 SIMD hot-path library ported from gajae-code with controlled comparative benchmarks against Bun/TypeScript and Rust memchr baselines. |
| [rattle-bench](https://github.com/apenugon/rattle-bench) | Rattle | Learning | Unproved | 0 | Apache-2.0 | Benchmark suite measuring fourteen axiom-free verified Rattle utility primitives compiled with whole-program O3 against popular crates.io packages and Rust std. |
| [rattle-bench (CS21B043)](https://github.com/CS21B043/rattle-bench) | Rattle | Learning | N/A | 0 | Apache-2.0 | Reproducible GitHub Actions benchmark suite comparing compiled Rattle binaries against C, Rust, Java and Python across classic algorithmic kernels. |
| [rattle-json-ratchets](https://github.com/MuncleUscles/rattle-json-ratchets) | Rattle + AnTT | Learning | N/A | 0 | Apache-2.0 | Benchmark and soundness arena pitting verified RFC 8259 JSON parsers written with Rattle and AnTT against competing formalization stacks. |
| [rattle-matmul](https://github.com/saromanov/rattle-matmul) | Rattle | Learning | N/A | 0 | none | Verified 256x256 i32 matrix multiplication study in Rattle featuring AnTT loop invariants, AVX2 disassembly inspection and controlled performance runs. |
| [sasso-rattle](https://github.com/momiji-rs/sasso-rattle) | Rattle | Learning | End-to-end | 0 | Apache-2.0 | Comparative benchmark repository porting parts of the sasso SCSS/SassScript compiler into Rattle with AnTT contracts and measurements against Rust and Dart Sass. |

## Learning and examples

_Tutorials, guides, annotated examples, starter templates, workshops and curated resource lists._

| Project | Ecosystem | Kind | Verification | Stars | License | Description |
|---|---|---|---|---:|---|---|
| [awesome-rattle (mikamika06)](https://github.com/mikamika06/awesome-rattle) | Rattle + AnTT | Learning | N/A | 24 | CC0-1.0 | Community-curated index of research papers, tutorials, prebuilt toolchains and third-party repositories for Rattle and AnTT. |
| [awesome-rattle (rattlelang)](https://github.com/rattlelang/awesome-rattle) | Rattle + AnTT | Learning | N/A | 15 | CC0-1.0 | CC0-licensed curated list of Rattle and AnTT crates, tools and guided pointers into upstream specifications and proofs. |
| [awesome-rattle (lahavi)](https://github.com/lahavi/awesome-rattle) | Rattle + AnTT | Learning | N/A | 10 | CC0-1.0 | Curated markdown directory indexing guides, discussions, tooling and community links for Rattle and AnTT. |
| [Awesome Rattle Finance](https://github.com/henryzhangpku/awesome-rattle-finance) | Rattle | Learning | N/A | 9 | Apache-2.0 | English and Chinese directory pairing browser experiments with Rattle sources and community libraries. Examples cover drawdowns, trading costs and valuation using portable WebAssembly builds. |
| [rattlebyexample](https://github.com/drpaneas/rattlebyexample) | Rattle + AnTT | Learning | N/A | 4 | Apache-2.0 | Interactive offline-capable tutorial site teaching Rattle and AnTT contracts through sixty-five annotated example programs and setup guides. |
| [rattle-example](https://github.com/luojia65/rattle-example) | Rattle | Learning | End-to-end | 3 | WTFPL | Minimal external Bazel workspace demonstrating custom repository rules and proof layout for standalone Rattle projects. |
| [rattlings](https://github.com/fkodom/rattlings) | Rattle + AnTT | Learning | End-to-end | 3 | MIT | Rustlings-style interactive exercise suite with over two hundred fifty .rt and three hundred forty .antt files guiding learners from basic syntax to writing AnTT proofs. |
| [awesome-rattle (linyiru)](https://github.com/linyiru/awesome-rattle) | Rattle + AnTT | Learning | N/A | 2 | CC0-1.0 | CC0-licensed reading list organizing official documentation, talks, proof papers and community utilities for Rattle and AnTT. |
| [awesome-rattle (Beig-Rules)](https://github.com/Beig-Rules/awesome-rattle) | Rattle + AnTT | Learning | N/A | 0 | MIT | Bilingual English and Persian field guide covering Rattle installation, contracts, AnTT proofs and runnable Bazel examples. |
| [learn-rattle](https://github.com/EuanSmith2/learn-rattle) | Rattle | Learning | N/A | 0 | none | Plain-English introductory site explaining Rattle's design, how it compares to Rust, local installation steps and agent-assisted proof workflows. |
| [rattle-by-example (mikamika06)](https://github.com/mikamika06/rattle-by-example) | Rattle + AnTT | Learning | N/A | 0 | Apache-2.0 | Unofficial documentation site mapping the upstream release architecture (source, MIR, proofs, x86-model) with Rust-to-Rattle comparisons and annotated programs. |
| [rattle-cheatsheet](https://github.com/Ezra-Zhao/rattle-cheatsheet) | Rattle + AnTT | Learning | N/A | 0 | MIT | One-page Chinese quick-reference guide summarizing Rattle contracts, AnTT proof checking, the formal x86 processor model and common developer questions. |
| [rattle-examples-fa](https://github.com/Beig-Rules/rattle-examples-fa) | Rattle + AnTT | Learning | N/A | 0 | MIT | Seven contract-first Rattle and AnTT example crates with bilingual Persian and English walkthroughs, verified in CI. |
| [rattle-verified-systems-poc](https://github.com/Andersonlimahw/rattle-verified-systems-poc) | Rattle + AnTT | Learning | End-to-end | 0 | none | Three compact systems proofs pairing Rattle implementations (bounded queue, transfer ledger and header parser) with twenty AnTT laws rechecked by the slow core checker on ARM64. |

---

Generated from `entries/*.toml` at `2026-12-21T14:40:34Z`. Do not edit `README.md` or `index.json` by hand.
