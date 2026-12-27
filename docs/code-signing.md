# Code signing policy

A signature tells Windows who made a file and that nobody changed it afterwards.

**The installers aren't signed yet.** That is why macOS warns you the first time, and why
the Windows installer, `LinguaMiner-Setup.exe`, isn't published for now: without a
signature, an antivirus can take it for something it isn't. Meanwhile, on Windows you
[paste one line](install-guide.md#windows). We want to sign it with the free certificate
that [SignPath Foundation](https://signpath.org) gives to open-source projects, and this
page is the policy it will follow.

## What gets signed

Only `LinguaMiner-Setup.exe`, and only when a version is published. It is built by
[GitHub Actions](https://github.com/thecopybookhare-cmd/lingua-miner/actions/workflows/release-assets.yml)
from the code in this repository, never on somebody's computer. The
[script that builds it](https://github.com/thecopybookhare-cmd/lingua-miner/tree/main/installer/windows)
is public too.

It carries the app's code and [uv](https://github.com/astral-sh/uv), the open-source
program that installs Python. We don't sign other people's programs as ours: uv goes in
exactly as its authors publish it, and the build stops if its checksum is not the
expected one.

## Who does what

One person looks after LinguaMiner, so the three roles are the same account:

- Writes and reviews the code: [thecopybookhare-cmd](https://github.com/thecopybookhare-cmd).
  Changes sent by others are read and tried before they go in.
- Approves each signature, by hand: [thecopybookhare-cmd](https://github.com/thecopybookhare-cmd).

## Privacy

The app has no account and no statistics. The [privacy policy](privacy.md) lists every
case in which it uses the internet, and how to turn off the ones that are optional.

## Changing your mind

*Settings → Apps → LinguaMiner → Uninstall* removes it. It asks before deleting your
words and cards.

## If something looks wrong

If a signed file does something it shouldn't, or your antivirus names a threat,
[tell us in private](https://github.com/thecopybookhare-cmd/lingua-miner/security/advisories/new).
