# Security

## Read this before running the harness

`minimal-harness` gives a language model an **unrestricted Bash shell** running as
the user who launched it. That is the point of the demonstration, and it is also its
principal hazard.

`HARNESS_ROOT` (`cwd=ROOT` in the code) sets a working directory. It is **not** a
sandbox. A command the model emits can:

- use absolute paths and traverse out of the working directory;
- reach the network;
- invoke any installed program;
- read environment variables, config files, keychains, and credentials;
- delete or modify any data the launching user can write.

The child process environment is an allowlist — `PATH`, `HOME`, `LANG` — rather than
a copy of the harness environment with `OPENAI_API_KEY` deleted, so a secret nobody
thought to name is not handed over by default. Commands run under
`bash --noprofile --norc -c`, because a non-interactive shell still sources whatever
`BASH_ENV` points at and a login shell re-sources the profile files, either of which
can restore what the allowlist withheld. A command that exceeds `COMMAND_TIMEOUT` is
killed by process group, so it leaves no children running. None of that stops a
command that reads a secret back from a file, a keychain, or a credential helper.

## Safe operation

- Run only inside an ephemeral container or VM, on a disposable checkout.
- Do not mount, and do not grant credentials to, anything you would mind losing.
- Restrict network egress at the container or VM boundary.
- Treat every model-emitted command as untrusted input, including commands
  influenced by repository content (prompt injection via files, issues, or test
  fixtures is in scope for this threat model and is **not** mitigated here).

## Reporting a vulnerability

This is an educational reference implementation with no security guarantees, and
the limitations above are documented rather than fixed. If you find a problem that
is *not* one of the documented limitations — for example, the API key is leaking
somewhere unexpected — please open a GitHub issue, or, if you would rather not
disclose it publicly, use GitHub's **Report a vulnerability** button on the
Security tab.
