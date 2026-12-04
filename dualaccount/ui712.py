#!/usr/bin/env python3
"""7.12: flat four choices; restore functional legacy selection and visible in-player adjustment.
No VPN, streaming engine, or CAL registration changes."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
host=root/"app/src/main/java/com/dd3boh/outertune"
def one(s,a,b):
    assert s.count(a)==1,(a[:180],s.count(a))
    return s.replace(a,b,1)
def edit(p,a,b): p.write_text(one(p.read_text(),a,b))
g=root/"app/build.gradle.kts"
edit(g,"versionCode = 100711","versionCode = 100712")
edit(g,'versionName = "7.11"','versionName = "7.12"')
for p in [root/"app/src/main/AndroidManifest.xml",*list((root/"app/src").glob("*/res/values*/*.xml"))]:
    s=p.read_text();t=s.replace("Polaris 7.11","Polaris 7.12")
    if s!=t:p.write_text(t)
# Use fresh leaf IDs so the host cannot reuse 7.11's browsable folder metadata.
# Preserve recognition of old cached identifiers, but never mutate during browsing.
p=host/"playback/BassChoice710.kt"
s=p.read_text()
s=one(s,'const val OPTION = "polaris:settings:710:option:"','const val OPTION = "polaris:settings:712:option:"')
s=one(s,'fun fromOption(id:String)=levels.firstOrNull{option(it)==id}','fun fromOption(id:String)=levels.firstOrNull{option(it)==id || "polaris:settings:710:option:"+it.name==id}')
p.write_text(s)

p=host/"playback/MediaLibrarySessionCallback.kt"
s=p.read_text()
s=one(s,'''                    PolarisErrorReport.record("AA710 Settings source="+browser.packageName+" maxActions="+browser.maxCommandsForMediaItems)
                    CarSearch.page(listOf(bassRoot710()),page,pageSize)''','''                    val actions=browser.maxCommandsForMediaItems>0
                    PolarisErrorReport.record("AA712 flat settings source="+browser.packageName+" maxActions="+browser.maxCommandsForMediaItems+" legacyHints="+browser.connectionHints.getInt("androidx.media.utils.MediaBrowserCompat.extras.CUSTOM_BROWSER_ACTION_LIMIT",0))
                    CarSearch.page(BassChoice710.levels.map { bassChoice710(it,actions) },page,pageSize)''')
a=s.index('                AaRoutes705.BASS, BassChoice710.ROOT -> {')
b=s.index('                Polaris613Nav.HOME ->',a)
s=s[:a]+'''                AaRoutes705.BASS, BassChoice710.ROOT -> {
                    // Old cached bass folder remains a direct list, never another submenu.
                    CarSearch.page(BassChoice710.levels.map { bassChoice710(it,browser.maxCommandsForMediaItems>0) },page,pageSize)
                }
'''+s[b:]
s=one(s,'''            .setTitle(name)
            .setSubtitle(if(!actions)"재생 화면 저음 버튼으로 변경" else if(selected)"선택됨 · 오른쪽 버튼으로 변경" else "오른쪽 버튼으로 선택")
            .setArtworkUri(drawableUri(icon))
            .setIsBrowsable(!detail)
            .setIsPlayable(false)''','''            .setTitle("저음줄임 "+name)
            .setSubtitle(if(selected)"선택됨" else null)
            .setArtworkUri(drawableUri(icon))
            .setIsBrowsable(false)
            .setIsPlayable(true)''')
s=one(s,'''        library.notifyChildrenChanged(AaRoutes705.SETTINGS,1,null)
        library.notifyChildrenChanged(AaRoutes705.LEGACY_SETTINGS,1,null)
        library.notifyChildrenChanged(BassChoice710.ROOT,4,null)
        library.notifyChildrenChanged(AaRoutes705.BASS,4,null)
        BassChoice710.levels.forEach { library.notifyChildrenChanged(BassChoice710.option(it),1,null) }''','''        library.notifyChildrenChanged(AaRoutes705.SETTINGS,4,null)
        library.notifyChildrenChanged(AaRoutes705.LEGACY_SETTINGS,4,null)
        library.notifyChildrenChanged(BassChoice710.ROOT,4,null)
        library.notifyChildrenChanged(AaRoutes705.BASS,4,null)''')
s=one(s,'''        if(request!=null && (BassChoice710.choice(request.mediaId)!=null ||
                request.mediaId==BassChoice710.ROOT || AaRoutes705.bassItem(request.mediaId))) {
            PolarisErrorReport.record("AA711 blocked stale bass transport source="+controller.packageName)
            return Futures.immediateFailedFuture<MediaItemsWithStartPosition>(
                UnsupportedOperationException("Bass settings are never playback"))
        }''','''        val bass712=request?.mediaId?.let{BassChoice710.choice(it)}
        if(bass712!=null){
            com.dd3boh.outertune.polaris.RadioBass702.set(context,bass712)
            PolarisErrorReport.record("AA712 selected="+bass712.name+" via=legacy-transport source="+controller.packageName)
            (mediaSession as? MediaLibrarySession)?.let{refreshBass710(it)}
            service.refreshBassControl711()
            // The host may show Now Playing; never replace the station or queue.
            return Futures.immediateFailedFuture<MediaItemsWithStartPosition>(
                UnsupportedOperationException("Bass selected; leave playback unchanged"))
        }
        if(request!=null&&(request.mediaId==BassChoice710.ROOT||AaRoutes705.bassItem(request.mediaId))){
            return Futures.immediateFailedFuture<MediaItemsWithStartPosition>(
                UnsupportedOperationException("Settings folder is not playback"))
        }''')
s=s.replace("AA711 selected=","AA712 selected=")
p.write_text(s)
# Show current strength in a real icon, even where AA hides action labels.
# Four bars icons are purely presentational; the EQ implementation stays intact.
draw=root/"app/src/main/res/drawable"
for i in range(4):
    bars=[]
    for j,h in enumerate([5,9,13]):
        x=3+j*6
        fill="#FFFFFFFF" if j<i else "#55FFFFFF"
        bars.append(f'<path android:fillColor="{fill}" android:pathData="M{x},{20-h} H{x+4} V20 H{x} Z"/>')
    (draw/f"polaris712_bass_{i}.xml").write_text(
        '<vector xmlns:android="http://schemas.android.com/apk/res/android" android:width="24dp" android:height="24dp" android:viewportWidth="24" android:viewportHeight="24">'+
        '<path android:strokeColor="#FFFFFFFF" android:strokeWidth="1.5" android:pathData="M2,22 H21"/>'+''.join(bars)+'</vector>')
p=host/"playback/MusicService.kt"
s=p.read_text()
a=s.index('            val fmLayout707=(if(carActive704 && stream707!=null)listOf(')
b=s.index('            mediaSession.setCustomLayout(fmLayout707)',a)
s=s[:a]+'''            val currentBass712=com.dd3boh.outertune.polaris.RadioBass702.read(this)
            val bassIcon712=when(currentBass712){
                com.dd3boh.outertune.polaris.RadioBass702.Level.OFF->R.drawable.polaris712_bass_0
                com.dd3boh.outertune.polaris.RadioBass702.Level.WEAK->R.drawable.polaris712_bass_1
                com.dd3boh.outertune.polaris.RadioBass702.Level.MEDIUM->R.drawable.polaris712_bass_2
                com.dd3boh.outertune.polaris.RadioBass702.Level.STRONG->R.drawable.polaris712_bass_3
            }
            val fmLayout707=(if(carActive704)listOf(
                CommandButton.Builder()
                    .setCustomIconResId(bassIcon712)
                    .setDisplayName("저음줄임: "+currentBass712.label)
                    .setSessionCommand(androidx.media3.session.SessionCommand(AaRoutes705.BASS_CYCLE,android.os.Bundle.EMPTY))
                    .build()
            )else emptyList()) + if(carActive704 && stream707!=null)listOf(
                CommandButton.Builder().setCustomIconResId(R.drawable.music_note)
                    .setDisplayName("Streaming")
                    .setSessionCommand(androidx.media3.session.SessionCommand(AaRoutes705.STREAM,android.os.Bundle.EMPTY))
                    .build()
            )else emptyList()
'''+s[b:]
p.write_text(s)
# Preserve current-process diagnostic priority for the new AA log marker.
p=host/"polaris/PolarisErrorReport.kt"
edit(p,'it.contains("AA710")||it.contains("AA711")||','it.contains("AA710")||it.contains("AA711")||it.contains("AA712")||')
cb=(host/"playback/MediaLibrarySessionCallback.kt").read_text()
assert 'AA712 flat settings' in cb
assert 'via=legacy-transport' in cb
assert 'AA710 choice detail=' not in cb
assert '재생 화면 저음 버튼으로 변경' not in cb
assert 'via=radio-custom-control' in cb
print("PASS 7.12: direct four leaves, legacy level changes restored, no selection subfolders, independent radio strength control")
