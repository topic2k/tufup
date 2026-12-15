# Upgrading tufup (python-tuf 7)

This guide explains how to upgrade an existing project from an older `tufup`
release (based on `python-tuf` 4 or earlier) to the current `tufup` release,
which is built on top of **`python-tuf` 7** and **`securesystemslib` 1.0**.

Most of the changes are *internal*, but a few of them are **breaking** and
require action, especially on the *repo*-side. Please read this document
carefully before upgrading a production repository.

> **Always make a backup of your keystore and repository metadata before you
> start.** Test the upgrade on a copy first.

## What changed, and why

The jump to `python-tuf` 7 comes with a major upgrade of `securesystemslib`
(from `0.26` to `1.0`). `securesystemslib` 1.0 **removed** the legacy
`interface` module and the `SSlibSigner`, in favor of the new *signer API*.
At the same time, `python-tuf` 6.0 changed how the client bootstraps and
stores trusted root metadata, and removed its built-in `requests`-based
fetcher.

`tufup` has been adapted to these changes (see
[tufup issue #141](https://github.com/dennisvang/tufup/issues/141)).

## Dependency and platform changes

- **Python:** support for Python 3.8 has been dropped. Python **3.10 or newer**
  is now required because `python-tuf` 7 requires it.
- **`tuf`:** pinned to `7.0.*` (was `4.0.*`).
- **`securesystemslib`:** now requires `>=1.0.0`, and the `pynacl` extra is no
  longer used (only the `crypto` extra is needed).
- **`requests`:** is now a *direct* dependency (`>=2.28.1`), because `tufup`
  vendors a `requests`-based fetcher for its per-session authentication
  feature (see below).

If you pin `tufup`'s dependencies yourself, update your own constraints
accordingly.

## Breaking change: key file format (repo-side)

This is the most important change for repository maintainers.

Because the legacy `securesystemslib` key interface was removed, `tufup` no
longer reads or writes keys in the old `securesystemslib` JSON format. The
on-disk key file format has changed:

| Key file            | Old format                                   | New format                                             |
|---------------------|----------------------------------------------|--------------------------------------------------------|
| **private** key     | `securesystemslib` JSON                       | PEM / PKCS8 (`pyca/cryptography`)                       |
| **public** key (`.pub`) | `securesystemslib` ed25519 public-key JSON | JSON containing the `keyid` plus the `SSlibKey` dict    |

The **filenames** are unchanged (a private key `<key_name>` with a matching
public key `<key_name>.pub`), only the **content** of the files is different.

As a result, **private key files created by an older `tufup` release can no
longer be loaded directly** by the new release. You have two options:

### Option A (recommended): rotate your keys

The cleanest and most secure path is to generate brand new keys with the new
`tufup` and perform a normal *key rotation* / root update, so that clients
already in the field can update to the new trusted root.

1. Generate new key pairs (new format) for the role(s) you want to rotate, for
   example with the CLI:

   ```
   tufup keys <key_name> ...
   ```

2. Replace the old key(s) and re-sign, e.g. using `Repository.replace_key(...)`
   (or `Repository.add_key(...)` / threshold signing), then publish the
   changes:

   ```python
   repo.replace_key(
       old_key_name='root',
       new_public_key_path='keystore/root.pub',
       new_private_key_encrypted=True,
   )
   repo.publish_changes(private_key_dirs=['keystore'])
   ```

3. Deploy the updated metadata (including the new versioned `root.json`) to your
   server, exactly as for any other release.

Because `root` metadata is versioned, clients holding an older trusted root can
follow the root chain to the new root, provided the new root is signed by a
threshold of the *previous* root keys as well (this is what `replace_key`
handles for you).

> ⚠️ Keep signing new root versions with enough of the **old** keys until all
> clients have caught up, otherwise clients cannot verify the new root.

### Option B (advanced): convert your existing keys

If you want to keep your existing keys (and thus keep the existing `keyid`s and
avoid a root rotation), you can convert your old private keys to the new
PEM/PKCS8 format. The underlying ed25519 key material is the same, so the
computed `keyid`s — and therefore your existing metadata — remain valid.

Conversion must read the **old** key format, which requires the *old*
`securesystemslib`. Do the conversion **before** upgrading (in a separate
environment that still has the old `securesystemslib`/`tufup` installed), then
re-write each private key as PEM/PKCS8 and each public key in the new JSON
format.

> **Verify carefully.** After converting, confirm that the resulting public
> keys produce the *same* `keyid`s as those already present in your `root.json`.
> If the `keyid`s differ, fall back to Option A (key rotation).

If in doubt, prefer Option A.

## Client-side changes

The client-side changes are largely **transparent** to application developers,
but you should be aware of them:

- **Explicit root bootstrap.** As of `python-tuf` 6.0, `tuf.ngclient.Updater`
  requires an explicit `bootstrap` argument (the trusted root metadata bytes).
  `tufup.client.Client` handles this automatically by reading the trusted
  `root.json` that you ship in the client's `metadata_dir`. You still need to
  distribute a trusted `root.json` with your application, exactly as before.
- **`root_history` directory.** `python-tuf` now stores versioned root metadata
  in a `root_history/` sub-directory inside the client metadata directory, and
  keeps `root.json` pointing at the current trusted version. On Windows,
  creating symlinks usually requires elevated privileges, so `tufup` copies the
  current root to `root.json` (a regular file) instead of using a symlink. This
  matches `tufup`'s historic behavior. Expect to see a new `root_history/`
  folder appear next to `root.json` on the client.
- **Vendored requests fetcher.** `python-tuf` 6.0 removed its built-in
  `requests`-based fetcher. Because `tufup` relies on `requests` for its
  per-session authentication (`AuthRequestsFetcher`, used with `session_auth`),
  `tufup` now vendors its own `RequestsFetcher`. The public API
  (`Client`, `AuthRequestsFetcher`, `session_auth`) is unchanged.

For most applications, upgrading the client simply means bumping the `tufup`
dependency and rebuilding your application bundle. Your existing trusted
`root.json` continues to work, unless you rotated keys (Option A above), in
which case clients will pick up the new root automatically as part of the
normal update cycle.

## Upgrade checklist

1. Back up your keystore and repository metadata.
2. Ensure you are on Python 3.10 or newer.
3. Upgrade `tufup` (and let it pull in `tuf==7.0.*`,
   `securesystemslib>=1.0.0`, and `requests`).
4. Migrate your keys (Option A: rotate, recommended — or Option B: convert).
5. Re-sign and publish your metadata, and deploy to your server.
6. Rebuild and release your client application with the updated `tufup`.
7. Keep the previous root keys signing new root versions until all clients have
   updated.

## References

- tufup issue tracking this upgrade:
  <https://github.com/dennisvang/tufup/issues/141>
- `securesystemslib` 1.0 changelog:
  <https://github.com/secure-systems-lab/securesystemslib/blob/main/CHANGELOG.md#securesystemslib-v100>
- `python-tuf` releases:
  <https://github.com/theupdateframework/python-tuf/releases>
