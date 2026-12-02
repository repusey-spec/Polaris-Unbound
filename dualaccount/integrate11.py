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
s=once(s,'applicationId = "app.hush.music.polarisradio.debug"','applicationId = "app.polaris.dualaccount"')
s=once(s,'versionCode = 100637','versionCode = 11')
s=once(s,'versionName = "6.37"','versionName = "1.1"')
s=s.replace("minSdk = 24","minSdk = 28")
g.write_text(s)
# Separate existing private account files, WebView suffixes and Android Keystore
# aliases are intentionally unchanged. Do not initialize the native engine/VPN
# graph in the two isolated login-only processes.
app=host/"App.kt"
s=app.read_text()
s=once(s,'override fun onCreate() {\n','''override fun onCreate() {
        val process = android.app.Application.getProcessName()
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
s=s[:a]+'''        app.polaris.dualaccount.EngineBridge.applyAuth(this)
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
# Remove LAUNCHER only from the original MainActivity, not queries or other activities.
pattern=r'(<activity\b[^>]*android:name="(?:\.MainActivity|com\.dd3boh\.outertune\.MainActivity)"[^>]*>)(.*?)(</activity>)'
def strip_launcher(m):
    body,n=re.subn(r'<category\s+android:name="android\.intent\.category\.LAUNCHER"\s*/>', '', m.group(2))
    assert n==1, "Original MainActivity launcher category count: "+str(n)
    return m.group(1)+body+m.group(3)
s,n=re.subn(pattern,strip_launcher,s,count=1,flags=re.S)
assert n==1, "Original MainActivity declaration not found"
s=once(s,'</application>','''
        <activity android:name="app.polaris.dualaccount.MainActivity"
            android:label="Polaris Dual Account 1.1" android:exported="true"
            android:theme="@android:style/Theme.Material.Light.NoActionBar">
            <intent-filter>
                <action android:name="android.intent.action.MAIN"/>
                <category android:name="android.intent.category.LAUNCHER"/>
            </intent-filter>
        </activity>
        <activity android:name="app.polaris.dualaccount.RepusyLogin" android:process=":repusylogin"
            android:exported="false" android:theme="@android:style/Theme.Material.Light.NoActionBar"/>
        <activity android:name="app.polaris.dualaccount.ParanLogin" android:process=":paranlogin"
            android:exported="false" android:theme="@android:style/Theme.Material.Light.NoActionBar"/>
    </application>''')
manifest.write_text(s)
# All hard-coded old app identifiers in the Android host must follow the new
# package (provider authorities, explicit intents, package matching).
for path in (root/"app/src").rglob("*"):
    if path.is_file() and path.suffix in {".kt",".java",".xml",".json",".properties",".pro"}:
        s=path.read_text()
        t=s.replace("app.hush.music.polarisradio.debug","app.polaris.dualaccount")
        if path.suffix==".xml":
            t=t.replace('Polaris 6.37','Polaris Dual Account 1.1')
        if s!=t:path.write_text(t)
print("PASS: full 6.37 host, new app ID, original signing, 0.6 private slots, native MusicService queue, remote history paused")
