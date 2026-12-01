#!/usr/bin/env python3
"""6.34: rebuild from 6.32, single owner of voice queue, bounded resource lifetime."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
pkg=root/"app/src/main/java/com/dd3boh/outertune"
def one(s,a,b):
    assert s.count(a)==1, f"anchor {a[:120]!r}: {s.count(a)}"
    return s.replace(a,b,1)
def edit(p,a,b):
    p.write_text(one(p.read_text(),a,b))
cb=pkg/"playback/MediaLibrarySessionCallback.kt"
s=cb.read_text()
# No retained queue acknowledgements, no change to SessionPlayer.
s=one(s,"import kotlinx.coroutines.delay\n","import kotlinx.coroutines.delay\nimport kotlinx.coroutines.cancel\nimport kotlinx.coroutines.sync.withLock\n")
s=one(s,"    var toggleLike: () -> Unit = {}","""    private val polarisSearchMutex = kotlinx.coroutines.sync.Mutex()
    fun polarisDispose() {
        scope.cancel()
        searchedOnline = null
        carLiked = null
        toggleLike = {}
        toggleStartRadio = {}
        toggleLibrary = {}
    }

    override fun onDisconnected(session: MediaSession, controller: MediaSession.ControllerInfo) {
        PolarisErrorReport.record("AA-controller-disconnect package=" + controller.packageName)
        super.onDisconnected(session, controller)
    }

    var toggleLike: () -> Unit = {}""")
s=one(s,"        val connectionResult = super.onConnect(session, controller)","""        val connectionResult = super.onConnect(session, controller)
        PolarisErrorReport.record("AA-controller-connect package=" + controller.packageName +
            " accepted=" + connectionResult.isAccepted)""")
s=one(s,'        Log.d(TAG, "MediaLibrarySessionCallback.onSetMediaItems")','''        Log.d(TAG, "MediaLibrarySessionCallback.onSetMediaItems")
        val started = SystemClock.elapsedRealtime()
        val source = controller.packageName
        PolarisErrorReport.record("AA-set-items source=" + source + " count=" + mediaItems.size +
            " search=" + (mediaItems.firstOrNull()?.requestMetadata?.searchQuery != null))''')
s=one(s,"                if (result != null) Futures.immediateFuture(result)",'''                PolarisErrorReport.record("AA-set-result source=" + source +
                    " success=" + (result != null) + " ms=" + (SystemClock.elapsedRealtime() - started))
                if (result != null) Futures.immediateFuture(result)''')
s=one(s,"            is SearchPlay.Radio -> startSearchRadio(plan.seed)","            is SearchPlay.Radio -> polarisSearchQueue(plan.seed, found, title)")
# A search queue is assembled before returning success; Media3 is its only loader.
# Try native recommendations briefly, then use already-available search results.
# No second asynchronous playQueue competing with Media3.
a=s.index("    private suspend fun startSearchRadio(seed: Song)")
b=s.index("\n    /**",a)
s=s[:a]+'''    private suspend fun polarisSearchQueue(seed: Song, found: List<Song>, title: String): MediaItemsWithStartPosition? {
        val selected = seed.toMediaMetadata()
        val related = try {
            withTimeoutOrNull(1200L) { YouTubeQueue.radio(selected).getInitialStatus() }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            null
        }
        val ordered = if (related != null && related.items.isNotEmpty()) {
            (listOf(selected) + related.items.filter { it.id != selected.id }).distinctBy { it.id }.take(48)
        } else {
            (listOf(selected) + found.map { it.toMediaMetadata() }.filter { it.id != selected.id })
                .distinctBy { it.id }.take(24)
        }
        PolarisErrorReport.record("AA-search-queue size=" + ordered.size +
            " recommended=" + (related != null && related.items.isNotEmpty()))
        val continuation = ordered.lastOrNull { !it.isLocal }?.id
        return startExternalQueue(ordered.map { it.toMediaItem() }, 0, C.TIME_UNSET,
            related?.title ?: title, continuation, PlayOrigin.SEARCH)
    }
''' +s[b:]
s=one(s,'''        when (player.playbackState) {
            Player.STATE_IDLE -> player.prepare()
            Player.STATE_ENDED -> player.seekToDefaultPosition()
        }
        player.play()
        return null''','''        val index = player.currentMediaItemIndex
        if (index !in 0 until player.mediaItemCount) return null
        // No side-effect play followed by a deliberate error. Preserve the current board,
        // item index and position; Media3 alone applies the resume request.
        val position = if (player.playbackState == Player.STATE_ENDED) 0L else player.currentPosition.coerceAtLeast(0L)
        return MediaItemsWithStartPosition(
            List(player.mediaItemCount) { player.getMediaItemAt(it) }, index, position)''')
s=one(s,'''        title: String = context.getString(R.string.android_auto),
    ): MediaItemsWithStartPosition? {''','''        title: String = context.getString(R.string.android_auto),
        continuation: String? = null,
        origin: PlayOrigin = PlayOrigin.EXTERNAL,
    ): MediaItemsWithStartPosition? {''')
s=one(s,'''            delta = false,
            startIndex = startIndex
        ) ?: return null
        q.origin = PlayOrigin.EXTERNAL.code''','''            delta = false,
            continuationEndpoint = continuation,
            startIndex = startIndex
        ) ?: return null
        q.origin = origin.code''')
s=one(s,"private suspend fun searchCar(query: String): List<Song> = findForCar(query).songs",
    "private suspend fun searchCar(query: String): List<Song> = findForCar(PolarisVoiceRouter.musicQuery(query)).songs")
s=one(s,"    private suspend fun findForCar(query: String): CarFound {","""    private suspend fun findForCar(query: String): CarFound =
        polarisSearchMutex.withLock { findForCarLocked(query) }

    private suspend fun findForCarLocked(query: String): CarFound {""")
s=one(s,'''        val found = findForCar(query)
        // Playable and not browsable.''','''        val found = findForCar(PolarisVoiceRouter.musicQuery(query))
        // Playable and not browsable.''')
# Keep the 6.32 immediate acknowledgement behaviour; asynchronous real count, no forced
# additional search in the immediate callback. A new query cancels a previous count job.
s=one(s,"    override fun onSearch(\n","    private var polarisCountJob: kotlinx.coroutines.Job? = null\n\n    override fun onSearch(\n")
s=one(s,"import kotlinx.coroutines.cancel\n","import kotlinx.coroutines.cancel\nimport kotlinx.coroutines.launch\n")
s=one(s,'''        session.notifySearchResultChanged(browser, query, 1, params)
        return Futures.immediateFuture(LibraryResult.ofVoid())''','''        PolarisErrorReport.record("AA-search source=" + browser.packageName + " length=" + query.length)
        polarisCountJob?.cancel()
        polarisCountJob = scope.launch {
            val count = try {
                withTimeoutOrNull(7500L) { if (query.isBlank()) 0 else carSearchItems(query).size } ?: 0
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                0
            }
            session.notifySearchResultChanged(browser, query, count, params)
            PolarisErrorReport.record("AA-search-count=" + count)
        }
        return Futures.immediateFuture(LibraryResult.ofVoid())''')
s=one(s,'        Log.d(TAG, "MediaLibrarySessionCallback.onGetSearchResult: $query, page $page of $pageSize")','''        Log.d(TAG, "MediaLibrarySessionCallback.onGetSearchResult: $query, page $page of $pageSize")
        PolarisErrorReport.record("AA-get-search source=" + browser.packageName + " page=" + page)''')
cb.write_text(s)
ms=pkg/"playback/MusicService.kt"
edit(ms,"    override fun onGetSession(controllerInfo: MediaSession.ControllerInfo) = mediaSession",'''    override fun onGetSession(controllerInfo: MediaSession.ControllerInfo): MediaLibrarySession {
        com.dd3boh.outertune.polaris.PolarisErrorReport.record("AA-get-session source=" + controllerInfo.packageName)
        return mediaSession
    }''')
edit(ms,"        mediaSession.release()\n","        mediaLibrarySessionCallback.polarisDispose()\n        mediaSession.release()\n")
# A single shared dispatcher per radio factory, but a fresh physical connection pool
# when network identity changes. Do not cancel live audio from a still-valid network.
p=pkg/"polaris/PolarisDirectRadioCalls.kt"
edit(p,"    private val lock = Any()","    private val lock = Any()\n    private val polarisDispatcher = okhttp3.Dispatcher()")
edit(p,"            client = OkHttpClient.Builder()\n","            client = OkHttpClient.Builder()\n                .dispatcher(polarisDispatcher)\n")
p=pkg/"polaris/PolarisProtectedSocketFactory.kt"
s=p.read_text()
a=s.index("    override fun createSocket(host: String, port: Int): Socket")
b=s.index("\n}",a)
s=s[:a]+'''    private inline fun connected(block: Socket.() -> Unit): Socket {
        val s = createSocket()
        try {
            s.block()
            return s
        } catch (e: Exception) {
            runCatching { s.close() }
            throw e
        }
    }
    override fun createSocket(host: String, port: Int): Socket = connected { connect(InetSocketAddress(network.getAllByName(host).first(), port)) }
    override fun createSocket(host: InetAddress, port: Int): Socket = connected { connect(InetSocketAddress(host, port)) }
    override fun createSocket(host: String, port: Int, local: InetAddress, localPort: Int): Socket = connected { bind(InetSocketAddress(local, localPort)); connect(InetSocketAddress(network.getAllByName(host).first(), port)) }
    override fun createSocket(host: InetAddress, port: Int, local: InetAddress, localPort: Int): Socket = connected { bind(InetSocketAddress(local, localPort)); connect(InetSocketAddress(host, port)) }
''' + s[b:]
p.write_text(s)
p=pkg/"polaris/PolarisRadioHttpConnection.kt"
edit(p,"override fun disconnect() { call?.cancel(); response?.close(); response = null; connected = false }",
    "override fun disconnect() { call?.cancel(); response?.close(); call = null; response = null; connected = false }")
p=pkg/"polaris/PolarisRouteIpProbe.kt"
edit(p,"                while (true) {\n                    val started",'''                // Coalesce rapid handovers without leaving an old verified state displayed.
                delay(1000L)
                while (true) {
                    val started''')
edit(p,"delay((30_000L - (android.os.SystemClock.elapsedRealtime() - started)).coerceAtLeast(0L))",
    "delay((60_000L - (android.os.SystemClock.elapsedRealtime() - started)).coerceAtLeast(1000L))")
# Diagnostic VM violations cannot grow an unbounded executor work queue.
p=pkg/"polaris/PolarisResourceDiagnostics.kt"
edit(p,'''            val executor = Executors.newSingleThreadExecutor { task ->
                Thread(task, "PolarisResourceDiag").apply { isDaemon = true }
            }''','''            val executor = java.util.concurrent.ThreadPoolExecutor(
                1, 1, 0L, java.util.concurrent.TimeUnit.MILLISECONDS,
                java.util.concurrent.ArrayBlockingQueue<Runnable>(32),
                java.util.concurrent.ThreadFactory { task ->
                    Thread(task, "PolarisResourceDiag").apply { isDaemon = true }
                },
                java.util.concurrent.ThreadPoolExecutor.DiscardPolicy()
            )''')
# Address cache in the original engine was unbounded, keep a modest LRU only.
p=pkg/"playback/StreamAddresses.kt"
edit(p,"    private val kept = HashMap<String, Kept>()",'''    private val kept = object : LinkedHashMap<String, Kept>(32, 0.75f, true) {
        override fun removeEldestEntry(eldest: MutableMap.MutableEntry<String, Kept>?): Boolean =
            size > 256
    }''')
# Existing production identity and certificate, monotonic upgrade from rejected 6.33.
g=root/"app/build.gradle.kts"
edit(g,"versionCode = 100632","versionCode = 100634")
edit(g,'versionName = "6.32"','versionName = "6.34"')
for p in [root/"app/src/main/AndroidManifest.xml",*list((root/"app/src").glob("*/res/values*/*.xml"))]:
    s=p.read_text()
    if "Polaris 6.32" in s: p.write_text(s.replace("Polaris 6.32","Polaris 6.34"))
p=pkg/"polaris/PolarisVpnActivity.kt"
p.write_text(p.read_text().replace("Polaris 6.32 · WireGuard","Polaris 6.34 · WireGuard"))
assert "polarisAckLists" not in (pkg/"playback/SessionPlayer.kt").read_text()
assert "service.playQueue(YouTubeQueue.radio(song)" not in cb.read_text()
assert "AA-set-result source=" in cb.read_text()
print("6.34 source gates passed: 6.32 base, one Media3 queue owner, lifecycle logging, bounded resources")
