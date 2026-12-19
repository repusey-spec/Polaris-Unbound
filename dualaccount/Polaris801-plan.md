# Polaris 8.01 UI completion (2026-12-19)
## Source and compatibility
- Baseline is verified Polaris 8.0 artifact 17286442391, commit 3efa361287f41068aac80b07848d55aa3ecdd523, run 50431398529.
- Continue PR #79 on dev/polaris-800-ui, no merge until phone/PC DHU/car testing.
- Keep package app.hush.music.polarisradio.debug and original certificate. Bump code to 100801.
- InterTune 0.12.10 remains the engine. Preserve YouTube playback, voice search, dual-account auth and playlists/likes, downloads, external playlist import, local music, split VPN routes and both independent Polaris EQ profiles. Source hash checks protect critical files.
## Requirements carried forward
- Polaris phone UI: home / radio / streaming (former library) / phone MP3; search microphone, playback history, local music, yoon/hyo instant account switch, settings; home likes and quick picks. Maintain 8.0 implementation and existing AA dual hearts, compact AA BASS/ALTO, cycle playback modes; no sleep timer.
- Single-line VPN: direct IP+KR -> music VPN IP+country, refresh at right; normal bar scrolls out with content. Global VPN failure overlay remains independent of normal bar.
- Radio: recent stations, KR/LA/SF/NY; last region retained. Drop frequent-station tab and favorite controls. No phone low-cut toggle in player; EQ settings and AA BASS/ALTO retained. Full player shows actual 0.68 song and listener messages for kr1/kr2 only, original endpoints through protected physical network; poll only while visible. Add radio settings for message order and Back exit.
- Mini players: X closes playback (not pause), dismisses mini; existing previous/next and player opening stay. Hide mini during full player. No floating plus above player; create/import playlists remains on playlists filter menu.
- Settings: remove obsolete entrypoints and corresponding search results. Keep theme, useful gestures, audio, diagnostics/backup/download/local/AA/VPN/account and playlist controls. Simplify fixed player buttons/navigation; retire anonymous usage telemetry; preserve existing playback route-document transport. VPN native screen visually follows app palette with rounded controls, account/server/auto/diagnostic groups; no VPN controller changes.
- Distinguish yoon/hyo account selection from a Google account's internal YouTube channel/profile selection. Expose existing verified per-slot channel-mode login activity directly under Account and sync.
## Verification
- Static patch check, protected-file hashes, existing core regression tests, compile, signed universal APK checks. New phone, PC DHU, and real car runtime remain unverified until tested.
- 8.0 historical AA fixes preserved but the cold AA initialization issue, sustained list emission and rate-limit cause are not independently reproduced or declared resolved here.
- Legacy song/chat availability only KBS Cool FM and MBC FM4U; live server availability and the refreshed VPN appearance need runtime tests.
