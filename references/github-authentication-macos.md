# GitHub Authentication on macOS

## Purpose

Use the normal credential-consuming application so macOS Keychain can request
user approval without exposing the credential to the agent, terminal output,
logs, commands, or chat.

This runbook applies to GitHub authentication on MG's Mac. It does not authorize
opening Keychain Access, searching credential items, retrieving secrets, or
controlling authentication UI on the user's behalf.

## Operation routing

| Operation | Authentication path |
|---|---|
| Local `git status`, `diff`, `add`, or `commit` | No GitHub authentication required |
| HTTPS `git fetch`, `pull`, `push`, or authenticated remote check | Git with `git-credential-osxkeychain` |
| Repository creation, Pages settings, releases, issues, or other GitHub API work | Authenticated GitHub CLI (`gh`) keyring or normal OAuth/device flow |
| SSH Git remote | SSH agent and its normal user-controlled passphrase prompt; do not substitute it for an explicitly requested HTTPS flow |
| Commit signing | The configured signing system; separate from GitHub network authentication |

## Non-negotiable credential boundary

- Invoke the ordinary `git` or `gh` command that needs authentication and let
  macOS or GitHub present its normal user-controlled prompt.
- Leave every Keychain, OAuth, device-code, browser, passphrase, and account
  approval decision to the user.
- Never open or navigate Keychain Access through Computer Use or browser tools.
- Never use `security find-generic-password -w`, `git credential fill`,
  `git-credential-osxkeychain get`, clipboard inspection, shell substitution,
  environment dumping, or another mechanism that returns a reusable secret to
  the agent or terminal output.
- Never ask the user to paste a token, password, private key, passphrase, or
  one-time code into chat.
- Never place a token in a command argument, URL, repository file, shell history,
  log, screenshot, generated document, or Git remote.
- A user's request to authenticate authorizes the normal consumer-mediated
  prompt only. It does not authorize credential-store inspection or retrieval.

## HTTPS Git workflow

Use this path for an existing HTTPS GitHub remote:

1. Confirm the intended account, repository owner, repository name, remote URL,
   branch, and whether the operation is read-only or mutating.
2. Inspect the local repository state before a push. Preserve unrelated user
   changes and do not commit or transmit files outside the named scope.
3. Verify that the remote uses `https://github.com/...` when HTTPS is the
   requested protocol.
4. Run the ordinary Git operation. Let `git-credential-osxkeychain` request
   access if macOS needs confirmation.
5. Ask the user to approve or deny the macOS prompt themselves. Do not automate
   that prompt.
6. Verify the command result without querying or displaying the credential.

`git commit` is local. Do not describe ordinary commits as requiring GitHub or
Keychain access. A separately configured commit-signing key may have its own
user-controlled prompt.

If an HTTPS Git request reaches GitHub but reports that a repository is missing,
verify the owner and repository identifier. Git cannot create a missing GitHub
repository; repository creation requires the GitHub website or authenticated
GitHub API access.

## GitHub CLI workflow

Use `gh` for GitHub account and API operations such as:

- creating a repository;
- changing repository visibility or settings;
- configuring GitHub Pages;
- managing releases, issues, pull requests, or repository metadata.

Before a mutating API operation:

1. Verify the active account with `gh auth status --hostname github.com` and,
   when needed, `gh api user --jq .login`.
2. Do not display `gh auth token`, token values, credential locations, or verbose
   output that could expose authentication material.
3. Confirm the exact external side effect, destination account, repository, and
   visibility at action time.
4. Run only the scoped `gh` command needed for the approved action.
5. Verify the resulting repository, setting, or publication state through a
   read-only `gh` query.

GitHub CLI does not automatically adopt an arbitrary personal access token that
was saved for the Git credential helper. If `gh` is not authenticated, prefer
its normal OAuth/device flow. The user may instead register a personal access
token privately through their own terminal; the agent must not retrieve it from
Keychain or receive it through chat.

## Authentication and recovery

Preferred recovery order:

1. Retry the normal consumer command only when the failure was transient and no
   prompt or decision is still pending.
2. Verify the intended account, host, protocol, remote, and repository spelling.
3. Let the user complete a normal Keychain or GitHub authorization prompt.
4. For `gh`, use its normal OAuth/device login or ask the user to repair its
   keyring credential privately.
5. If normal authentication still fails, stop and report the confirmed failure,
   what remains unknown, and the narrowest user action needed to continue.

Do not respond to an authentication failure by searching Keychain, retrieving a
token, weakening credential storage, switching to insecure storage, adding broad
token scopes, or changing protocols without the user's direction.

## Token and permission hygiene

- Prefer the least privilege that supports the named operation.
- Do not add organization administration, repository deletion, package,
  workflow, key-management, or other unrelated permissions “just in case.”
- A classic personal access token with `repo` is broad and may reach private
  repositories. Prefer GitHub's normal OAuth/device flow when practical.
- Let the user choose token expiration, rotation, revocation, and Keychain item
  changes.
- After a bounded task, report unnecessary permissions that the user may remove;
  do not silently alter authentication or revoke credentials.

## Public repository and Pages checkpoint

Creating a public repository, pushing files, or enabling GitHub Pages transmits
content externally. Before each first-time public action, verify:

- the exact GitHub account and repository spelling;
- public versus private visibility;
- the local files and commit that will be transmitted;
- that secrets, personal data, private records, and unrelated files are absent;
- the Pages source branch and folder or approved deployment workflow;
- the expected public repository and Pages URLs.

After publication, verify the remote commit, repository visibility, Pages source,
and live URL without exposing credentials.
