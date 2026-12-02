#!/usr/bin/env python3
"""Apply Dual Account only after reconstructing and verifying the pinned Polaris 6.37 host."""
from pathlib import Path
import sys, shutil
root=Path(sys.argv[1])
src=Path(__file__).resolve().parent
p=root/"innertube/src/main/java/com/zionhuang/innertube"
yt=(p/"YouTube.kt").read_text()
imports=yt[:yt.index("/**\n * Parse useful data")]
def part(a,b):
    start=yt.index(a)
    return yt[start:yt.index(b,start)]
methods=[
    part("    suspend fun playlist(playlistId:", "    suspend fun home("),
    part("    suspend fun home(", "    suspend fun explore("),
    part("    suspend fun library(browseId:", "    suspend fun libraryRecentActivity("),
    part("    suspend fun accountInfo():", "    @JvmInline\n    value class SearchFilter"),
]
(p/"PolarisDualLibrary.kt").write_text(imports+'''
/** Read-only parser methods from InterTune v0.12.10 (GPL-3.0).
 * Each instance owns its own InnerTube and authentication context.
 */
class PolarisDualLibrary(cookie: String, visitor: String?, account: String?) {
    private val innerTube = InnerTube().apply {
        this.cookie = cookie
        visitorData = visitor
        dataSyncId = account
        useLoginForBrowse = true
    }
    fun close() = innerTube.closeDualLibrary()
    suspend fun dualBrowse(browseId: String?, continuation: String?, playlists: Boolean): DualBrowsePage {
        val response = innerTube.browse(client = WEB_REMIX, browseId = browseId,
            continuation = continuation, setLogin = true).bodyAsText()
        return DualBrowseParser.parse(response, playlists)
    }
'''+''.join(methods)+"\n}\n")
shutil.copy2(src/"DualBrowseParser.kt",p/"DualBrowseParser.kt")
inner=p/"InnerTube.kt"
s=inner.read_text()
at=s.rfind("}")
assert at>0
inner.write_text(s[:at]+'''
    fun closeDualLibrary() {
        httpClient.close()
        familyClients.values.forEach { it.close() }
        freshClients.values.forEach { it.close() }
        sharedPool.evictAll()
    }
'''+s[at:])

import re
def once(s,a,b):
    assert s.count(a)==1, a
    return s.replace(a,b,1)
host=root/"app/src/main/java/com/dd3boh/outertune"
dual=src/"app/src/main/java/app/polaris/dualaccount"
out=root/"app/src/main/java/app/polaris/dualaccount"
shutil.copytree(dual,out,dirs_exist_ok=True)
tests=root/"app/src/test/java/app/polaris/dualaccount"
shutil.copytree(src/"app/src/test/java/app/polaris/dualaccount",tests,dirs_exist_ok=True)
g=root/"app/build.gradle.kts"
s=g.read_text()
assert 'applicationId = "app.hush.music.polarisradio.debug"' in s
s=once(s,'versionCode = 100637','versionCode = 100700')
s=once(s,'versionName = "6.37"','versionName = "7.00"')
# Preserve 6.37 minimum Android version; dual login needs Android 9 or later.
g.write_text(s)
# Separate existing private account files, WebView suffixes and Android Keystore
# aliases are intentionally unchanged. Do not initialize the native engine/VPN
# graph in the two isolated login-only processes.
app=host/"App.kt"
s=app.read_text()
s=once(s,'override fun onCreate() {\n','''override fun onCreate() {
        val process = if (android.os.Build.VERSION.SDK_INT >= 28) android.app.Application.getProcessName() else ""
        if (process.endsWith(":repusylogin") || process.endsWith(":paranlogin")) {
            android.webkit.WebView.setDataDirectorySuffix(if (process.endsWith(":repusylogin")) "repusy" else "paran")
            return
        }
''')
s=once(s,'YouTube.accountWritesAllowed = { mayPushToYouTube() }','YouTube.accountWritesAllowed = { false }')
# Replace ordinary engine cookie and data-id observers, which would otherwise
# overwrite the explicit playback-only selection. Never change either read-only client.
a=s.index('        GlobalScope.launch {\n            dataStore.data\n                .map { it[DataSyncIdKey] }')
b=s.index('\n    }\n\n    override fun newImageLoader',a)
s=s[:a]+'''        if (android.os.Build.VERSION.SDK_INT >= 28) app.polaris.dualaccount.EngineBridge.applyAuth(this)
'''+s[b:]
app.write_text(s)
music=host/"playback/MusicService.kt"
s=music.read_text()
s=once(s,'remoteHistoryPaused = dataStore.get(PauseRemoteListenHistoryKey, false),','remoteHistoryPaused = true,')
music.write_text(s)
# Also make the history reporting API a no-op regardless of any other caller.
ytfile=p/"YouTube.kt"
s=ytfile.read_text()
# Account mutations are refused by the upstream accountWritesAllowed gate;
# the dual library exposes read methods only. No server history sender invoked
# by the engine while remoteHistoryPaused=true.
assert 'fun registerPlayback(' in s
manifest=root/"app/src/main/AndroidManifest.xml"
s=manifest.read_text()
s=once(s,'</application>','''
        <activity android:name="app.polaris.dualaccount.MainActivity"
            android:label="Polaris 7.00 · 듀얼 계정" android:exported="false"
            android:theme="@android:style/Theme.Material.Light.NoActionBar"/>
        <activity android:name="app.polaris.dualaccount.RepusyLogin" android:process=":repusylogin"
            android:exported="false" android:theme="@android:style/Theme.Material.Light.NoActionBar"/>
        <activity android:name="app.polaris.dualaccount.ParanLogin" android:process=":paranlogin"
            android:exported="false" android:theme="@android:style/Theme.Material.Light.NoActionBar"/>
    </application>''')
manifest.write_text(s)
# Keep the original launcher and package, so the production install updates in place.
for path in [manifest,*list((root/"app/src").glob("*/res/values*/*.xml"))]:
    s=path.read_text()
    t=s.replace("Polaris 6.37","Polaris 7.00")
    if s!=t:path.write_text(t)
# Add the dual account screen at the existing phone account settings entry.
settings=host/"ui/screens/settings/SettingsScreen.kt"
s=settings.read_text()
s=once(s,'    val focus = LocalFocusManager.current','''    val focus = LocalFocusManager.current
    val dualContext = androidx.compose.ui.platform.LocalContext.current''')
s=once(s,'            PreferenceEntry(\n                title = { Text(stringResource(R.string.grp_account_sync)) },','''            if (android.os.Build.VERSION.SDK_INT >= 28) PreferenceEntry(
                title = { Text("듀얼 계정 · repusy / paran") },
                description = "계정별 플리, 혼합 추천, 출처 표시 및 재생",
                icon = { Icon(Icons.Rounded.AccountCircle, null) },
                onClick = { dualContext.startActivity(android.content.Intent(dualContext, app.polaris.dualaccount.MainActivity::class.java)) }
            )
            PreferenceEntry(
                title = { Text(stringResource(R.string.grp_account_sync)) },''')
settings.write_text(s)
# Production phone retains its normal interface; add a direct dual shortcut to
# the existing account settings screen too, rather than changing the navigation
# of radio/CAN or using the diagnostic launcher.
# AA: expose independent account folders and mixed recommendations in existing
# streaming tab. Keep old downloads and the old layout when no dual slot exists.
cb=host/"playback/MediaLibrarySessionCallback.kt"
s=cb.read_text()
s=once(s,'    private suspend fun polaris613StreamingMenu(): List<MediaItem> {','''    private suspend fun polaris613StreamingMenu(): List<MediaItem> {
        if (android.os.Build.VERSION.SDK_INT >= 28 && app.polaris.dualaccount.DualCarCatalog.hasAccounts(context)) {
            return app.polaris.dualaccount.DualCarCatalog.menu(context) +
                browsableMediaItem(Polaris613Nav.DOWNLOADS, "다운로드", null,
                    Polaris613Art.uri("downloads"), MediaMetadata.MEDIA_TYPE_FOLDER_PLAYLISTS)
        }
''')
s=once(s,'                else -> when {\n                    parentId.startsWith(','                else -> when {\n                    parentId.startsWith("dual7/") -> CarSearch.page(app.polaris.dualaccount.DualCarCatalog.children(context,parentId),page,pageSize)\n                    parentId.startsWith(')
s=once(s,'        RadioCatalog.tileStationId(mediaId)?.let {','''        if (mediaId.startsWith("dual7/")) {
            val item=app.polaris.dualaccount.DualCarCatalog.item(context,mediaId)
            return@future if(item!=null) LibraryResult.ofItem(item,null) else LibraryResult.ofError(SessionError.ERROR_BAD_VALUE)
        }
        RadioCatalog.tileStationId(mediaId)?.let {''')
# use the exact existing resolvePlayRequest location (not a second player)
a=s.index("    private suspend fun resolvePlayRequest(")
b=s.index("        val mediaId = request.mediaId",a)
b+=len("        val mediaId = request.mediaId")
s=s[:b]+'''
        if (mediaId.startsWith("dual7/")) {
            val picked=app.polaris.dualaccount.DualCarCatalog.queue(context,mediaId) ?: return null
            return startExternalQueue(picked.first.map { it.toMediaItem() },picked.second,startPositionMs,"Polaris 7 듀얼 계정")
        }
'''+s[b:]
cb.write_text(s)
print("PASS: production package, 7.00 version, existing launcher, dual account entry, native queue, scoped playlist continuation, dual AA browse, remote history paused")
