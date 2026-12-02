# Polaris Dual Account 0.1
Independent package app.polaris.dualaccount; read-only diagnostic build.
InterTune v0.12.10 commit 4ff39e9e12a20f93d5dfd24c52fe925cbbb50020. Reuses upstream GPL-3.0 parsers; source prepared by prepare.py. No player, Android Auto, WireGuard, Python runtime, or production app changes.
Sign in to each slot using the official Google page in its own WebView process, then explicitly save on music.youtube.com. Android Keystore AES-GCM, one private file per slot. No credential logging or third-party transfer. Google may reject embedded WebView sign-in; do not bypass restrictions. Both account identities must be verified. Refresh independently in parallel; counts and titles, bounded continuations, recommendations interleaved by video ID. In-memory list results only; encrypted authentication survives restarts. Network uses Android routing, not production app's integrated VPN. Test in a network that can access YouTube Music.

## 0.2
Preserves 0.1 package, signer, encrypted per-slot data, library and recommendation modules. Restores InterTune-style main-frame app-link handling and page-history/finish observation. Allows HTTPS Google/YouTube family navigation and leaves internal frames alone. Automatically verifies only on the actual music.youtube.com page with a session cookie. Per-slot reset only at explicit sign-in; no 2FA bypass. Copyable bounded diagnostic contains no raw URL, cookie, account identity or token. Actual sign-in success must be verified on device.

## 0.3
Removes the HTTPS host allowlist after 0.2 diagnostics showed a blocked HTTPS redirect. Normal HTTPS navigation and bounded app-link recovery; non-HTTPS main-frame navigation remains blocked, TLS errors remain fatal. Login capture is still strictly on https://music.youtube.com, using independent slot storage and verified account identity. Diagnostics include sanitized hostnames only (never paths, query strings, tokens or cookies). No changes to library or account store.

## 0.4
Same application ID, signer, per-slot account encryption, WebView data and login code as 0.3. Independent stage outcomes and sanitized query diagnostics. Library/track list browsing uses the original authenticated InnerTube transport with expanded read-only response parser, multiple continuation tokens, and no requirement for playlistSetVideoId or thumbnail on song rows. Partial continuation failures retain fetched rows. Recommendation and account validation use the existing InterTune code. No live account test in CI.

## 0.5
Retains 0.4 authentication and recommendations unchanged. Compares existing InterTune playlist sorting continuation routes in the verified account, unions results by playlist ID, diagnoses skipped renderer entries (titles only, locally copied), and recognizes playlist play endpoints. No guessing alternate accounts or changing stored credentials. A successful response is not proof the full actual library was returned.
