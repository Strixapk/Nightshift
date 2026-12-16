# Releasing Nightshift

Nightshift.command runs the files in this checkout and skips the updater. The browser port stays independent. Only the Windows consumer launcher checks for updates. No service runs between launches.

## Build locally

Use Python 3.9 or newer with Pillow, OpenSSL and NSIS 3 on the build machine. Download the [Python 3.14.9 Windows x64 embeddable package](https://www.python.org/downloads/release/python-3149/) as a ZIP. The build checks its SHA-256 digest before extraction. An unsigned local build skips updates.

```sh
python3 -B build_windows.py /path/to/python-3.14.9-embed-amd64.zip
```

For a Windows smoke test, double-click the resulting executable in a clean Windows 10 or 11 x64 account. Test keyboard input, a quiz, reopening a draft, offline launch and canceling first-use setup. Complete an online grade with a test account. Verify the score and the local save after reopening.

## Publish an approved commit

The Mac tester pushes main to Strixapk/Nightshift through a repository-specific SSH key. Use a linear release history. The commit count is the increasing build number. Never rewrite released history.

Keep the original 3072-bit RSA private key in release-local/signing.pem and back it up privately. Only release.pub belongs in Git. A replacement key will not work with existing copies. Never commit the private key, credentials, personal study data, or local imports.

After the requested changes have been reviewed and committed, run the publisher from this folder.

```sh
python3 -B publish.py /path/to/python-3.14.9-embed-amd64.zip --browser
```

This runs tests, builds the executable, verifies the signed update and pushes main and a version tag. On the printed GitHub page attach Nightshift.exe and Nightshift.update and publish the release as latest. With an authenticated GitHub CLI, omit --browser to publish both files directly. The Windows smoke test runs when a release is published. Local commits stay in testing until published.

On launch, the consumer checks the latest release, downloads a newer Nightshift.update and verifies its RSA signature before using any code. A missing connection, older version, invalid signature or damaged package falls back to a verified cached copy or the bundled app. The app allows three seconds for the online check. It never executes a raw branch or an unsigned download. Updates include the terminal app, grader integration, prompt templates and starter decks. New starter files are added only if missing. The embedded Python runtime and launcher change only when a new executable is installed.

The release signature protects the app updates. It is independent of Windows Authenticode. The downloadable executable itself is not Authenticode signed.
