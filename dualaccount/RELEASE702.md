# 7.02 verification gate
Based on 7.01 63ad0dab3aea82cedf5eaa8eb32c5687524f013d. Existing production package and signer unchanged.

- AA: explicit three streaming tiles + recommended song rows; no downloads tile; English fixed menu labels; account detail titles; real cover provider with colored R/P badges.
- Moods & Genres: pinned InterTune category and browse APIs; public playlists/album queues.
- Radio: frequent grid, regional rows and program/time subtitles.
- Home: 2 recent radios and 2 audible tracks, migration from last music.
- Home gear: replaces Home search action only; search remains in other tabs. AA host controls actual location, columns, and custom playback buttons.
- Radio bass: Off/Strong/Medium/Weak, independent music EQ, selected source only, persisted.
- Like actions: separate isolated authenticated clients, validated account identity, no write if status unknown. Host button count and server writes require real account/device verification.
- VPN X icon: retained route health predicate; new line artwork.

Source anchors + unit tests run before assembly. Device tests required for AA geometry, account writes, live playback, radio EQ and artwork.
