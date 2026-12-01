#!/usr/bin/env python3
"""6.33: preserve native search radio; acknowledge already-applied Media3 queue without reloading it."""
from pathlib import Path
import sys

root = Path(sys.argv[1])
pkg = root / "app/src/main/java/com/dd3boh/outertune"
cb = pkg / "playback/MediaLibrarySessionCallback.kt"
sp = pkg / "playback/SessionPlayer.kt"

def one(s, a, b):
    assert s.count(a) == 1, f"Expected unique anchor {a[:120]!r}, got {s.count(a)}"
    return s.replace(a, b, 1)

s = cb.read_text()
s = one(s, "request?.let { resolvePlayRequest(it, startPositionMs) }",
    "request?.let { resolvePlayRequest(it, startPositionMs, mediaSession.player as? SessionPlayer) }")
s = one(s, "private suspend fun resolvePlayRequest(request: MediaItem, startPositionMs: Long): MediaItemsWithStartPosition?",
    "private suspend fun resolvePlayRequest(request: MediaItem, startPositionMs: Long, sessionPlayer: SessionPlayer?): MediaItemsWithStartPosition?")
s = one(s, "if (query.isEmpty()) return continueCurrentQueue()",
    "if (query.isEmpty()) return continueCurrentQueue(sessionPlayer)")
s = one(s, "if (target is PlayRequest.Resume) return continueCurrentQueue()",
    "if (target is PlayRequest.Resume) return continueCurrentQueue(sessionPlayer)")
s = one(s, 'return playFound(searchCar(query), picked = null, title = context.getString(R.string.queue_from_search, query))',
    'return playFound(searchCar(query), picked = null, title = context.getString(R.string.queue_from_search, query), sessionPlayer = sessionPlayer)')
s = one(s, 'return playFound(searchCar(target.query), picked = target.songId, title = context.getString(R.string.android_auto))',
    'return playFound(searchCar(target.query), picked = target.songId, title = context.getString(R.string.android_auto), sessionPlayer = sessionPlayer)')
s = one(s, "private suspend fun playFound(found: List<Song>, picked: String?, title: String): MediaItemsWithStartPosition?",
    "private suspend fun playFound(found: List<Song>, picked: String?, title: String, sessionPlayer: SessionPlayer?): MediaItemsWithStartPosition?")
s = one(s, "is SearchPlay.Radio -> startSearchRadio(plan.seed)",
    "is SearchPlay.Radio -> startSearchRadio(plan.seed, sessionPlayer)")
s = one(s, '''    private suspend fun startSearchRadio(seed: Song): MediaItemsWithStartPosition? {
        val song = seed.toMediaMetadata()
        service.playQueue(YouTubeQueue.radio(song), replace = true, isRadio = true, origin = PlayOrigin.SEARCH)
        withTimeoutOrNull(SONG_IN_PLAYER_MS) { service.currentMediaMetadata.first { it?.id == song.id } }
        return null
    }''', '''    private suspend fun startSearchRadio(seed: Song, sessionPlayer: SessionPlayer?): MediaItemsWithStartPosition? {
        val song = seed.toMediaMetadata()
        val priorRun = service.queueBoard.getCurrentQueue()?.runId
        service.playQueue(YouTubeQueue.radio(song), replace = true, isRadio = true, origin = PlayOrigin.SEARCH)
        val ready = withTimeoutOrNull(SONG_IN_PLAYER_MS) {
            while (service.currentMediaMetadata.value?.id != song.id ||
                service.queueBoard.getCurrentQueue()?.runId == priorRun) {
                delay(25)
            }
            true
        } == true
        val result = if (ready) sessionPlayer?.polarisAcknowledgeQueue(song.id) else null
        Log.i(TAG, "AA voice search acknowledgement: " + (result != null))
        return result
    }''')
s = one(s, "private suspend fun continueCurrentQueue(): MediaItemsWithStartPosition?",
    "private suspend fun continueCurrentQueue(sessionPlayer: SessionPlayer?): MediaItemsWithStartPosition?")
s = one(s, '''        player.play()
        return null
    }''', '''        player.play()
        val result = sessionPlayer?.polarisAcknowledgeQueue()
        Log.i(TAG, "AA voice resume acknowledgement: " + (result != null))
        return result
    }''')
# Preserve real query in notification (browser's key), normalize lookup consistently.
s = one(s, 'private suspend fun searchCar(query: String): List<Song> = findForCar(query).songs',
    'private suspend fun searchCar(query: String): List<Song> = findForCar(PolarisVoiceRouter.musicQuery(query)).songs')
s = one(s, '''        session.notifySearchResultChanged(browser, query, 1, params)
        return Futures.immediateFuture(LibraryResult.ofVoid())''', '''        return scope.future {
            val count = if (query.isBlank()) 0 else try {
                carSearchItems(query).size
            } catch (e: kotlinx.coroutines.CancellationException) {
                throw e
            } catch (e: Exception) {
                reportException(e)
                0
            }
            session.notifySearchResultChanged(browser, query, count, params)
            Log.i(TAG, "AA search result count=" + count)
            LibraryResult.ofVoid()
        }''')
s = one(s, '''        val found = findForCar(query)
        // Playable and not browsable.''', '''        val found = findForCar(PolarisVoiceRouter.musicQuery(query))
        // Playable and not browsable.''')
cb.write_text(s)

s = sp.read_text()
s = one(s, "import androidx.media3.common.Player\n",
    "import androidx.media3.common.Player\nimport androidx.media3.session.MediaSession.MediaItemsWithStartPosition\n")
s = one(s, "    private val listeners = LinkedHashSet<Player.Listener>()", '''    private val listeners = LinkedHashSet<Player.Listener>()

    // Media3 1.8.0 MediaUtils forwards the exact immutable result list through
    // PlayerWrapper to this ForwardingPlayer. Suppress only that list instance,
    // once: normal queue changes (even identical tracks) must still be applied.
    private val polarisAckLists = java.util.ArrayDeque<List<MediaItem>>()

    fun polarisAcknowledgeQueue(expectedId: String? = null): MediaItemsWithStartPosition? {
        val index = currentMediaItemIndex
        if (index !in 0 until mediaItemCount) return null
        if (expectedId != null && currentMediaItem?.mediaId != expectedId) return null
        val result = MediaItemsWithStartPosition(
            List(mediaItemCount) { getMediaItemAt(it) }, index, currentPosition.coerceAtLeast(0L)
        )
        while (polarisAckLists.size >= 8) polarisAckLists.removeFirst()
        polarisAckLists.addLast(result.mediaItems)
        return result
    }

    override fun setMediaItems(mediaItems: List<MediaItem>, startIndex: Int, startPositionMs: Long) {
        val pending = polarisAckLists.iterator()
        while (pending.hasNext()) {
            if (pending.next() === mediaItems) {
                pending.remove()
                android.util.Log.i("PolarisVoiceAck", "Already-applied queue acknowledged without reload")
                return
            }
        }
        super.setMediaItems(mediaItems, startIndex, startPositionMs)
    }''')
sp.write_text(s)

# Only version identity changes; leave package/signing and VPN source untouched.
g = root / "app/build.gradle.kts"
s = g.read_text()
s = one(s, "versionCode = 100632", "versionCode = 100633")
s = one(s, 'versionName = "6.32"', 'versionName = "6.33"')
g.write_text(s)
for p in [root / "app/src/main/AndroidManifest.xml", *list((root / "app/src").glob("*/res/values*/*.xml"))]:
    s = p.read_text()
    if "Polaris 6.32" in s:
        p.write_text(s.replace("Polaris 6.32", "Polaris 6.33"))
p = pkg / "polaris/PolarisVpnActivity.kt"
s = p.read_text()
p.write_text(s.replace("Polaris 6.32 · WireGuard", "Polaris 6.33 · WireGuard"))
print("6.33: native queue preserved; explicit success acknowledgement, one-shot identity guard, real search count")
