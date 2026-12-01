#!/usr/bin/env python3
"""6.37: fix AA liked-list fallback and refresh only; preserve 6.36 voice/VPN."""
from pathlib import Path
import hashlib
import sys
root=Path(sys.argv[1])
pkg=root/"app/src/main/java/com/dd3boh/outertune"
def one(s,a,b):
    assert s.count(a)==1, f"anchor {a[:120]!r}: {s.count(a)}"
    return s.replace(a,b,1)
def snapshot():
    return {p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (root/"app/src").rglob("*") if p.is_file()}
before=snapshot()
cb=pkg/"playback/MediaLibrarySessionCallback.kt"
original=cb.read_text()
s=original
a=s.index("    private suspend fun carLikedSongs(): List<Song> {")
b=s.index("    /** AA list subtitles and the item tap use the very same source. */",a)
s=s[:a]+'''    private var carLikedRetry: Pair<String, Long>? = null

    private suspend fun carLikedAccount(): String = listOf(
        context.dataStore[AccountEmailKey].orEmpty(),
        context.dataStore[AccountChannelHandleKey].orEmpty(),
        context.dataStore[DataSyncIdKey].orEmpty(),
        YouTube.useLoginForBrowse.toString(),
    ).joinToString("|")

    private suspend fun carLikedSongs(): List<Song> {
        val local = database.likedSongs(SongSortType.CREATE_DATE, descending = true).first()
        val account = carLikedAccount()
        val diskKey = account.takeIf { PolarisLikedSnapshot637.canPersist(it) }
        carLikedMutex.lock()
        try {
            val now = SystemClock.elapsedRealtime()
            val memory = carLiked?.takeIf { it.account == account }
            if (memory != null && now - memory.loadedAt in 0 until
                (if (memory.complete) 60_000L else 12_000L)) {
                return memory.songs
            }
            val saved = if (memory == null || !memory.complete) diskKey?.let {
                PolarisLikedSnapshot637.read(context, it)
            } else null
            val previous = memory ?: saved?.let { CarLiked(account, -60_000L, true, it) }
            val lastComplete = if (memory?.complete == true) memory.songs else saved
            fun fallback(reason: String): List<Song> {
                carLikedRetry = account to SystemClock.elapsedRealtime()
                if (previous != null) carLiked = previous
                val cached = lastComplete ?: previous?.songs
                val result = cached ?: local
                PolarisErrorReport.record("AA LM fallback reason=" + reason +
                    " source=" + (if (cached != null) "snapshot" else "local") +
                    " cached=" + (cached?.size ?: 0) + " local=" + local.size +
                    " returned=" + result.size)
                return result
            }
            if (carLikedAccount() != account) return emptyList()
            val retry = carLikedRetry
            if (retry != null && retry.first == account && now - retry.second in 0 until 12_000L) {
                return lastComplete ?: previous?.songs ?: local
            }

            val response = try {
                withTimeoutOrNull(7_000L) { YouTube.playlist("LM") }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                return fallback(e.javaClass.simpleName)
            }
            val firstError = response?.exceptionOrNull()
            if (firstError is CancellationException) throw firstError
            val first = response?.getOrNull()
            if (first == null) {
                if (carLikedAccount() != account) return emptyList()
                return fallback(firstError?.javaClass?.simpleName ?: "timeout")
            }
            val items = first.songs.toMutableList()
            var next = first.songsContinuation
            val followed = HashSet<String>()
            val deadline = SystemClock.elapsedRealtime() + 13_000L
            var pageFailure: String? = null
            while (next != null && followed.size < 12 &&
                followed.add(next) && SystemClock.elapsedRealtime() < deadline) {
                val token = next
                val timeout = (deadline - SystemClock.elapsedRealtime()).coerceIn(1L, 3_500L)
                val result = try {
                    withTimeoutOrNull(timeout) { YouTube.playlistContinuation(token) }
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                    pageFailure = e.javaClass.simpleName
                    null
                }
                val error = result?.exceptionOrNull()
                if (error is CancellationException) throw error
                val page = result?.getOrNull()
                if (page == null) {
                    pageFailure = pageFailure ?: error?.javaClass?.simpleName ?: "timeout"
                    break
                }
                if (page.songs.isEmpty() && page.continuation != null) {
                    pageFailure = "empty-page"
                    break
                }
                items.addAll(page.songs)
                next = page.continuation
            }
            val remote = items.distinctBy { it.id }.map { item ->
                val meta = item.toMediaMetadata()
                Song(
                    song = meta.toSongEntity().copy(liked = true),
                    artists = meta.artists.mapIndexed { index, artist ->
                        ArtistEntity(artist.id ?: ("aa/" + item.id + "/" + index), artist.name)
                    },
                )
            }
            if (carLikedAccount() != account) {
                PolarisErrorReport.record("AA LM account changed during request; discarded")
                return emptyList()
            }
            if (remote.isEmpty()) return fallback("empty-online-response")
            val complete = next == null && pageFailure == null
            if (PolarisLikedSnapshot637.keepComplete(complete, lastComplete?.size ?: 0, remote.size)) {
                return fallback("partial-" + (pageFailure ?: "page-limit"))
            }
            carLiked = CarLiked(account, SystemClock.elapsedRealtime(), complete, remote)
            carLikedRetry = null
            if (complete && diskKey != null) {
                val stored = PolarisLikedSnapshot637.write(context, diskKey, remote)
                PolarisErrorReport.record("AA LM snapshot stored=" + stored + " count=" + remote.size)
            }
            PolarisErrorReport.record("AA LM source=online tracks=" + remote.size +
                " complete=" + complete + " pages=" + (followed.size + 1) +
                " local=" + local.size + " ms=" + (SystemClock.elapsedRealtime() - now) +
                " partialReason=" + (pageFailure ?: if (complete) "none" else "page-limit"))
            return remote
        } finally {
            carLikedMutex.unlock()
        }
    }

'''+s[b:]
s=one(s,'''        val liked=try { carLikedSongs() } catch (_:Exception) { emptyList() }
        val available=if (liked.isNotEmpty()) liked else playlistSongs(PlaylistEntity.LIKED_PLAYLIST_ID)
''','''        val available=try {
            carLikedSongs()
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            val local = database.likedSongs(SongSortType.CREATE_DATE, descending = true).first()
            PolarisErrorReport.record("AA LM menu error=" + e.javaClass.simpleName +
                " source=local count=" + local.size)
            local
        }
''')
# Voice, playback and all other callback functions are unchanged by construction.
def strip_liked(src):
    a=src.index("    private suspend fun carLikedSongs(): List<Song> {")
    if "    private var carLikedRetry: Pair<String, Long>? = null" in src:
        a=src.index("    private var carLikedRetry: Pair<String, Long>? = null")
    b=src.index("    /** AA list subtitles and the item tap use the very same source. */",a)
    src=src[:a]+src[b:]
    a=src.index("    private suspend fun polaris613StreamingMenu(): List<MediaItem> {")
    b=src.index("    private fun polaris613Home(",a)
    return src[:a]+src[b:]
assert strip_liked(original)==strip_liked(s),"Unrelated callback code changed"
cb.write_text(s)
helper=pkg/"playback/PolarisLikedSnapshot637.kt"
helper.write_text(r'''package com.dd3boh.outertune.playback

import android.content.Context
import android.util.AtomicFile
import com.dd3boh.outertune.db.entities.ArtistEntity
import com.dd3boh.outertune.db.entities.Song
import com.dd3boh.outertune.db.entities.SongEntity
import java.io.File
import java.security.MessageDigest
import org.json.JSONArray
import org.json.JSONObject

/** Private account-scoped metadata cache only. No tokens, cookies or database edits. */
internal object PolarisLikedSnapshot637 {
    private const val MAX_SONGS = 5000
    private const val MAX_BYTES = 8 * 1024 * 1024
    fun canPersist(account: String): Boolean =
        account.endsWith("|true") &&
            account.substringBeforeLast("|").split("|").any { it.isNotBlank() }

    fun keepComplete(complete: Boolean, previousCount: Int, remoteCount: Int): Boolean =
        !complete && previousCount > 0 && previousCount >= remoteCount

    private fun key(account: String): String = MessageDigest.getInstance("SHA-256")
        .digest(account.toByteArray(Charsets.UTF_8)).joinToString("") {
            (it.toInt() and 255).toString(16).padStart(2, '0')
        }

    private fun file(context: Context) =
        AtomicFile(File(context.noBackupFilesDir, "polaris_liked_snapshot_637.json"))

    private fun nullable(o: JSONObject, key: String): String? =
        if (o.isNull(key)) null else o.optString(key).takeIf { it.isNotBlank() }

    fun read(context: Context, account: String): List<Song>? {
        if (!canPersist(account)) return null
        return runCatching {
            val f = file(context)
            if (f.baseFile.length() > MAX_BYTES) return null
            val bytes = f.readFully()
            if (bytes.size > MAX_BYTES) return null
            val obj = JSONObject(String(bytes, Charsets.UTF_8))
            if (obj.optInt("version") != 1 || obj.optString("account") != key(account)) return null
            val entries = obj.getJSONArray("songs")
            if (entries.length() !in 1..MAX_SONGS) return null
            (0 until entries.length()).map { index ->
                val o = entries.getJSONObject(index)
                val artists = o.getJSONArray("artists")
                Song(
                    song = SongEntity(id = o.getString("id"), title = o.getString("title"),
                        duration = o.optInt("duration", -1), thumbnailUrl = nullable(o, "thumb"),
                        localPath = null, liked = true, albumId = nullable(o, "albumId"),
                        albumName = nullable(o, "albumName")),
                    artists = (0 until artists.length()).map { i ->
                        val a = artists.getJSONObject(i)
                        ArtistEntity(a.getString("id"), a.getString("name"))
                    }
                )
            }
        }.getOrNull()
    }

    fun write(context: Context, account: String, songs: List<Song>): Boolean {
        if (!canPersist(account) || songs.size !in 1..MAX_SONGS) return false
        return runCatching {
            val entries = JSONArray()
            for (item in songs) {
                val s = item.song
                val artists = JSONArray()
                for (a in item.artists) artists.put(JSONObject().put("id", a.id).put("name", a.name))
                entries.put(JSONObject().put("id", s.id).put("title", s.title)
                    .put("duration", s.duration).put("thumb", s.thumbnailUrl ?: JSONObject.NULL)
                    .put("albumId", s.albumId ?: JSONObject.NULL)
                    .put("albumName", s.albumName ?: JSONObject.NULL).put("artists", artists))
            }
            val bytes = JSONObject().put("version", 1).put("account", key(account))
                .put("songs", entries).toString().toByteArray(Charsets.UTF_8)
            if (bytes.size > MAX_BYTES) return false
            val f = file(context)
            val stream = f.startWrite()
            try {
                stream.write(bytes)
                f.finishWrite(stream)
            } catch (e: Exception) {
                f.failWrite(stream)
                throw e
            }
            true
        }.getOrDefault(false)
    }
}
''')
auto=pkg/"playback/AutoCar.kt"
a=auto.read_text()
# Only the Streaming tab re-requests its existing children; no tile/row/voice changes.
a=one(a,'''    fun refreshHomeIfSelected() {
        if(tab == Polaris613Nav.HOME) load(tab)
    }

    private fun load(id: String?) {
        if (id == null || id == SETTINGS) return
        lifecycleScope.launch {
            lists[id] = session.children(id)
            if (tab == id) invalidate()
        }
    }''','''    fun refreshHomeIfSelected() {
        if(tab == Polaris613Nav.HOME) load(tab)
    }

    private var polarisLikedLoad: Job? = null

    init {
        lifecycleScope.launch {
            while (true) {
                delay(30_000L)
                if (tab == Polaris613Nav.STREAM &&
                    lifecycle.currentState.isAtLeast(androidx.lifecycle.Lifecycle.State.STARTED)) {
                    load(Polaris613Nav.STREAM)
                }
            }
        }
    }

    private fun load(id: String?) {
        if (id == null || id == SETTINGS) return
        if (id == Polaris613Nav.STREAM && polarisLikedLoad?.isActive == true) return
        val task = lifecycleScope.launch {
            lists[id] = session.children(id)
            if (tab == id) invalidate()
        }
        if (id == Polaris613Nav.STREAM) polarisLikedLoad = task
    }''')
auto.write_text(a)
test=root/"app/src/test/java/com/dd3boh/outertune/playback/PolarisLikedSnapshot637Test.kt"
test.parent.mkdir(parents=True,exist_ok=True)
test.write_text(r'''package com.dd3boh.outertune.playback

import org.junit.Assert.*
import org.junit.Test

class PolarisLikedSnapshot637Test {
    @Test fun cacheRequiresKnownSignedInAccount() {
        assertFalse(PolarisLikedSnapshot637.canPersist("|||true"))
        assertFalse(PolarisLikedSnapshot637.canPersist("user|||false"))
        assertTrue(PolarisLikedSnapshot637.canPersist("user|||true"))
    }
    @Test fun incompleteSmallerListDoesNotEraseCompleteSnapshot() {
        assertTrue(PolarisLikedSnapshot637.keepComplete(false, 146, 1))
        assertFalse(PolarisLikedSnapshot637.keepComplete(true, 146, 1))
        assertFalse(PolarisLikedSnapshot637.keepComplete(false, 0, 1))
        assertFalse(PolarisLikedSnapshot637.keepComplete(false, 100, 146))
    }
}
''')
g=root/"app/build.gradle.kts"
gs=one(g.read_text(),"versionCode = 100636","versionCode = 100637")
gs=one(gs,'versionName = "6.36"','versionName = "6.37"')
g.write_text(gs)
metadata=[root/"app/src/main/AndroidManifest.xml",*list((root/"app/src").glob("*/res/values*/*.xml"))]
for f in metadata:
    old=f.read_text()
    new=old.replace("Polaris 6.36","Polaris 6.37")
    if old!=new: f.write_text(new)
after=snapshot()
allowed={f.relative_to(root).as_posix() for f in [cb,helper,auto,test,*metadata]}
changed={k for k in before.keys()|after.keys() if before.get(k)!=after.get(k)}
assert changed <= allowed, f"Unexpected files {changed-allowed}"
assert "PolarisVoiceRouter.kt" not in " ".join(changed)
for k in sorted(changed): print("LIKED/METADATA ONLY:",k)
print("PASS: 6.36 voice callback outside liked functions and all protected sources unchanged")
