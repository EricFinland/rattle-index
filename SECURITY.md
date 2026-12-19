# Security policy

## What this repository is

The index links to external repositories; it does not host, mirror or vendor their code.
Upstream Rattle (`anthropics/rattle`) is an unaudited research preview, and third-party Bazel
modules can execute arbitrary build rules on your machine. Always inspect a repository before
building or depending on it.

## Reporting

Please do not open a public issue. Use GitHub's private vulnerability reporting:
**Security -> Report a vulnerability** on the repository page.

## Scope

Of particular interest:

- a listed project that is malicious, has been taken over, or now points somewhere other than its
  author's code (it is delisted first and investigated after);
- a Bazel snippet, AnTT mount snippet or repository link in the index, the site or `index.json`
  that leads to the wrong repository;
- the site (cross-site scripting through entry data) and the workflows (anything that lets an
  untrusted pull request run code with write access, secrets or shared proof caches).

Vulnerabilities in a listed project belong to its author: report them in that project's
repository.
