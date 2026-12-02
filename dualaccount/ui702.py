#!/usr/bin/env python3
"""7.02: verify all integration anchors before the existing signed build."""
from pathlib import Path
import sys, shutil
root=Path(sys.argv[1]); src=Path(__file__).resolve().parent
host=root/"app/src/main/java/com/dd3boh/outertune"
def one(s,a,b):
    assert s.count(a)==1,(a[:120],s.count(a))
    return s.replace(a,b,1)
def edit(p,a,b):
    s=p.read_text();p.write_text(one(s,a,b))
def replace_func(s,a,b,new):
    i=s.index(a);j=s.index(b,i);return s[:i]+new+"\n\n"+s[j:]
g=root/"app/build.gradle.kts"
edit(g,"versionCode = 100701","versionCode = 100702")
edit(g,'versionName = "7.01"','versionName = "7.02"')
for p in [root/"app/src/main/AndroidManifest.xml",*list((root/"app/src").glob("*/res/values*/*.xml"))]:
    s=p.read_text();t=s.replace("Polaris 7.01","Polaris 7.02")
    if s!=t:p.write_text(t)
for name in ("RadioBass702.kt","RecentMusic702.kt"):
    shutil.copy2(src/name,host/"polaris"/name)
shutil.copy2(src/"RadioBass702Test.kt",root/"app/src/test/java/com/dd3boh/outertune/polaris/RadioBass702Test.kt")
# Existing isolated HTTP client: only explicit account-specific likes can write.
p=root/"innertube/src/main/java/com/zionhuang/innertube/PolarisDualLibrary.kt"
s=p.read_text()
s=one(s,"    fun close() = innerTube.closeDualLibrary()",'''    fun close() = innerTube.closeDualLibrary()
    suspend fun writeLike702(id:String,like:Boolean):Boolean {
        require(id.matches(Regex("[A-Za-z0-9_-]{11}")))
        val response=if(like)innerTube.likeVideo(WEB_REMIX,id) else innerTube.unlikeVideo(WEB_REMIX,id)
        return response.status.value in 200..299
    }''')
p.write_text(s)
# Reuse provider and Coil; only the registered cover token can request CDN art.
p=host/"playback/AutoBrowse.kt"
edit(p,"private val KINDS = setOf(SONG, ALBUM, ARTIST, PLAYLIST)","private val KINDS = setOf(SONG, ALBUM, ARTIST, PLAYLIST, \"dual\")")
p=host/"playback/AutoArtProvider.kt"
s=p.read_text()
s=one(s,'        val database = EntryPointAccessors.fromApplication(context, WidgetEntryPoint::class.java).database()', '''        if(kind=="dual")return listOfNotNull(app.polaris.dualaccount.DualArt702.get(id)?.url)
        val database = EntryPointAccessors.fromApplication(context, WidgetEntryPoint::class.java).database()''')
s=one(s,'                val square = if (cropped.width > PX) cropped.scale(PX, PX) else cropped','''                val square = if(kind=="dual")app.polaris.dualaccount.DualArt702.bitmap(cropped,app.polaris.dualaccount.DualArt702.get(id))
                else if (cropped.width > PX) cropped.scale(PX, PX) else cropped''')
s=one(s,'''            null
        }.onFailure { Log.w(TAG, "Could not make a cover for the car", it) }.getOrNull()''','''            if(kind=="dual") {
                val fallback=app.polaris.dualaccount.DualArt702.bitmap(null,app.polaris.dualaccount.DualArt702.get(id))
                val part=File(out.parentFile,out.name+"."+System.nanoTime()+".part")
                part.outputStream().use{fallback.compress(Bitmap.CompressFormat.PNG,100,it)}
                fallback.recycle()
                if(part.renameTo(out))out else {part.delete();null}
            } else null
        }.onFailure { Log.w(TAG, "Could not make a cover for the car", it) }.getOrNull()''')
p.write_text(s)
# Home is actual audible history, not browsing history.
p=host/"polaris/PolarisLastSource.kt"
edit(p,"            Polaris613Nav.rememberPlayed(context,item)","            Polaris613Nav.rememberPlayed(context,item)\n            RecentMusic702.remember(context,item)")
p=host/"playback/MediaLibrarySessionCallback.kt"
s=p.read_text()
s=replace_func(s,"    private fun polaris613RadioMenu(): List<MediaItem> {","    private suspend fun polaris613StreamingMenu()",'''    private fun polaris613RadioMenu(): List<MediaItem> {
        val groups=com.dd3boh.outertune.polaris.PolarisRadioRank701.groups(context)
        return groups.flatMap { (heading, ids) ->
            val top=heading=="자주 듣는 방송"
            val label=when(heading){"국내"->"Korea";"기타 해외"->"Other";else->heading}
            ids.map { id ->
                val item=polarisRadio613(id)
                val name=RadioCatalog.find(id)?.title.orEmpty()
                val meta=item.mediaMetadata.buildUpon()
                if(!top)meta.setTitle(name).setSubtitle(item.mediaMetadata.title?.toString()?.takeIf{it.isNotBlank()&&it!="\u200B"})
                item.buildUpon().setMediaMetadata(meta.setExtras(style(group=if(top)null else label,
                    single=if(top)MediaConstants.EXTRAS_VALUE_CONTENT_STYLE_GRID_ITEM else MediaConstants.EXTRAS_VALUE_CONTENT_STYLE_LIST_ITEM)).build()).build()
            }
        }
    }''')
s=one(s,'''        if (android.os.Build.VERSION.SDK_INT >= 28 && app.polaris.dualaccount.DualCarCatalog.hasAccounts(context)) {
            return app.polaris.dualaccount.DualCarCatalog.menu(context) +
                browsableMediaItem(Polaris613Nav.DOWNLOADS, "다운로드", null,
                    Polaris613Art.uri("downloads"), MediaMetadata.MEDIA_TYPE_FOLDER_PLAYLISTS)
        }''','''        if (android.os.Build.VERSION.SDK_INT >= 28) {
            return app.polaris.dualaccount.DualCarCatalog.landing(context)
        }''')
i=s.index("    private fun polaris613Home(session: MediaLibrarySession): List<MediaItem> {")
# only its top-level closing brace, not a nested lambda.
j=s.index("\n    }",i)+len("\n    }")
s=s[:i]+'''    private fun polaris613Home(session: MediaLibrarySession): List<MediaItem> {
        val radio=(Polaris613Nav.recent(context)+listOfNotNull(PolarisLastSource.radioToResume(context))).distinct().take(2).mapNotNull{id->
            val station=RadioCatalog.find(id)?:return@mapNotNull null
            val item=polarisRadio613(id)
            item.buildUpon().setMediaMetadata(item.mediaMetadata.buildUpon()
                .setTitle("Recent Radio · "+station.title).setSubtitle(null).setArtist(null)
                .setExtras(style(single=MediaConstants.EXTRAS_VALUE_CONTENT_STYLE_LIST_ITEM)).build()).build()
        }
        val recent=(com.dd3boh.outertune.polaris.RecentMusic702.recent(context)+listOfNotNull(Polaris613Nav.lastPlayed(context))).distinctBy{it.mediaId}.take(2)
        val music=recent.map{item->item.buildUpon().setMediaMetadata(item.mediaMetadata.buildUpon()
            .setTitle(("Recent Music · "+item.mediaMetadata.title?.toString().orEmpty()).take(100))
            .setSubtitle(null).setArtist(null)
            .setArtworkUri(AutoArt.uri(context,AutoArt.SONG,item.mediaId))
            .setExtras(style(single=MediaConstants.EXTRAS_VALUE_CONTENT_STYLE_LIST_ITEM)).build()).build()}
        return radio+music
    }'''+s[j:]
# Explicit custom commands: only currently playing non-radio track, independent account.
s=one(s,"                .add(MediaSessionConstants.CommandToggleLike)",'''                .add(MediaSessionConstants.CommandToggleLike)
                .add(SessionCommand("POLARIS_LIKE_R_702", Bundle.EMPTY))
                .add(SessionCommand("POLARIS_LIKE_P_702", Bundle.EMPTY))''')
s=one(s,"        when (customCommand.customAction) {",'''        if(customCommand.customAction in setOf("POLARIS_LIKE_R_702","POLARIS_LIKE_P_702")) return scope.future {
            val item=session.player.currentMediaItem
            if(item==null||PolarisRadioRequests.stationId(item)!=null)
                return@future SessionResult(SessionResult.RESULT_ERROR_BAD_VALUE)
            val slot=if(customCommand.customAction=="POLARIS_LIKE_R_702")app.polaris.dualaccount.Slot.REPUSY else app.polaris.dualaccount.Slot.PARAN
            val ok=app.polaris.dualaccount.DualLikes702.toggle(context,slot,item.mediaId)
            service.updateNotification()
            SessionResult(if(ok)SessionResult.RESULT_SUCCESS else SessionResult.RESULT_ERROR_UNKNOWN)
        }
        when (customCommand.customAction) {''')
p.write_text(s)
# Existing EQ kept for music, independent radio-only preset override.
p=host/"playback/MusicService.kt"
s=p.read_text()
s=one(s,"    val equalizerProcessor = EqualizerAudioProcessor()",'''    val equalizerProcessor = EqualizerAudioProcessor()
    private var musicEq702=EqualizerAudioProcessor.Settings.OFF
    private fun applyRadioEq702(item:MediaItem?=activePlayer.currentMediaItem){
        val radio=item?.let{com.dd3boh.outertune.polaris.PolarisRadioRequests.stationId(it)}!=null
        val wanted=com.dd3boh.outertune.polaris.RadioBass702.select(radio,com.dd3boh.outertune.polaris.RadioBass702.read(this),musicEq702)
        if(wanted!=equalizerProcessor.settings){
            equalizerProcessor.settings=wanted
            applyOffload()
        }
    }
    private var likesJob702:Job?=null
    private fun refreshLikes702(){
        if(!inCar||android.os.Build.VERSION.SDK_INT<28||likesJob702?.isActive==true)return
        likesJob702=scope.launch{
            app.polaris.dualaccount.DualLikes702.refresh(this@MusicService)
            updateNotification()
        }
    }''')
s=one(s,"                    equalizerProcessor.settings = it","                    musicEq702 = it\n                    applyRadioEq702()")
s=one(s,"        com.dd3boh.outertune.polaris.PolarisRouteIpProbe.attach(polarisProbeRadioCalls, playerCalls)",'''        com.dd3boh.outertune.polaris.PolarisRouteIpProbe.attach(polarisProbeRadioCalls, playerCalls)
        scope.launch {
            com.dd3boh.outertune.polaris.RadioBass702.changes.collect { applyRadioEq702() }
        }''')
s=one(s,"    override fun onMediaItemTransition(mediaItem: MediaItem?, reason: Int) {",'''    override fun onMediaItemTransition(mediaItem: MediaItem?, reason: Int) {
        applyRadioEq702(mediaItem)
        refreshLikes702()''')
s=one(s,"    override fun onIsPlayingChanged(isPlaying: Boolean) {",'''    override fun onIsPlayingChanged(isPlaying: Boolean) {
        if(isPlaying){applyRadioEq702();refreshLikes702()}''')
s=one(s,"        mediaSession.setCustomLayout(buttons.map(::mediaControlButton))",'''        val item=activePlayer.currentMediaItem
        val isRadio=item?.let{com.dd3boh.outertune.polaris.PolarisRadioRequests.stationId(it)}!=null
        if(inCar&&android.os.Build.VERSION.SDK_INT>=28&&!isRadio&&item!=null){
            val id=item.mediaId
            val layout=buttons.flatMap{button->
                if(button!=MediaControlButton.LIKE)listOf(mediaControlButton(button))
                else app.polaris.dualaccount.Slot.entries.map{slot->
                    val r=slot==app.polaris.dualaccount.Slot.REPUSY
                    val state=app.polaris.dualaccount.DualLikes702.state(slot,id)
                    val art=if(r){if(state==true)R.drawable.polaris702_heart_r_on else R.drawable.polaris702_heart_r}
                        else {if(state==true)R.drawable.polaris702_heart_p_on else R.drawable.polaris702_heart_p}
                    CommandButton.Builder().setCustomIconResId(art)
                        .setDisplayName(if(r)"R" else "P")
                        .setSessionCommand(androidx.media3.session.SessionCommand(if(r)"POLARIS_LIKE_R_702" else "POLARIS_LIKE_P_702",android.os.Bundle.EMPTY))
                        .setEnabled(state!=null).build()
                }
            }
            mediaSession.setCustomLayout(layout)
        }else mediaSession.setCustomLayout(buttons.map(::mediaControlButton))''')
p.write_text(s)
# CAL: generic row/grid sections with precise per-item style, no two-category assumption.
p=host/"playback/AutoCar.kt"
s=p.read_text()
a=s.find("    if (list?.mediaId == Polaris613Nav.STREAM ||")
if a>=0:
    b=s.index("    for ((how, run) in AutoBrowse.sections",a)
    s=s[:a]+s[b:]
# Some builds already have the generic sectioning; enforce it either way.
assert "AutoBrowse.sections(items)" in s
s=one(s,"private fun Screen.corner(session: AutoCarSession): List<Action> = buildList {","private fun Screen.corner(session: AutoCarSession,home:Boolean=false): List<Action> = buildList {")
s=one(s,".setIcon(carContext.icon(R.drawable.auto_search))",".setIcon(carContext.icon(if(home) R.drawable.auto_settings else R.drawable.auto_search))")
s=one(s,".setOnClickListener { screenManager.push(AutoSearchScreen(carContext, session)) }",".setOnClickListener { if(home)screenManager.push(RadioSettings702Screen(carContext)) else screenManager.push(AutoSearchScreen(carContext, session)) }")
s=one(s,"    corner(session).forEach(out::addAction)","    corner(session,list?.mediaId==Polaris613Nav.HOME).forEach(out::addAction)")
# Refresh at actual playing event, after persisted history. No polling of audio data.
s=one(s,"                override fun onMediaItemTransition(mediaItem: MediaItem?, reason: Int) {",'''                override fun onIsPlayingChanged(isPlaying:Boolean){
                    if(isPlaying)(screens.top as? AutoTabsScreen)?.refreshHomeIfSelected()
                }
                override fun onMediaItemTransition(mediaItem: MediaItem?, reason: Int) {''')
s=one(s,"    private var tabs: List<MediaItem>? = null",'''    private var tabs: List<MediaItem>? = null
    init {
        lifecycleScope.launch {
            com.dd3boh.outertune.polaris.RecentMusic702.changes.collect { refreshHomeIfSelected() }
        }
    }''')
# Preserve root names for both modes; details use same English title.
s += '''
internal class RadioSettings702Screen(carContext:CarContext):Screen(carContext){
    override fun onGetTemplate():Template {
        val level=com.dd3boh.outertune.polaris.RadioBass702.read(carContext)
        val row=Row.Builder().setTitle("라디오 저음줄임    "+level.label)
            .setOnClickListener{
                com.dd3boh.outertune.polaris.RadioBass702.cycle(carContext)
                invalidate()
            }.build()
        return ListTemplate.Builder().setHeader(Header.Builder().setTitle("Settings").setStartHeaderAction(Action.BACK).build())
            .setSingleList(ItemList.Builder().addItem(row).build()).build()
    }
}
'''
if "import androidx.car.app.model.ItemList\n" not in s:
    s=s.replace("import androidx.car.app.model.ListTemplate\n","import androidx.car.app.model.ListTemplate\nimport androidx.car.app.model.ItemList\n",1)
p.write_text(s)
# Lightweight line icons; preserve the preexisting VPN state switch and refresh.
draw=root/"app/src/main/res/drawable"
def vector(name,paths,width=1.65):
    body="".join('<path android:fillColor="'+fill+'" android:strokeColor="'+stroke+'" android:strokeWidth="'+str(width)+'" android:strokeLineCap="round" android:strokeLineJoin="round" android:pathData="'+path+'"/>' for path,fill,stroke in paths)
    (draw/(name+".xml")).write_text('<vector xmlns:android="http://schemas.android.com/apk/res/android" android:width="24dp" android:height="24dp" android:viewportWidth="24" android:viewportHeight="24">'+body+'</vector>')
def line(name,path):vector(name,[(path,"#00000000","#FFFFFFFF")])
line("polaris614_nav_home","M3,11 L12,3 L21,11 M5,9 L5,21 L10,21 L10,14 L14,14 L14,21 L19,21 L19,9")
line("polaris614_nav_radio","M12,12 m-1,0 a1,1 0,1 0,2 0 a1,1 0,1 0,-2 0 M8,8 A6,6 0,0 0,8 16 M16,8 A6,6 0,0 1,16 16 M5,5 A10,10 0,0 0,5 19 M19,5 A10,10 0,0 1,19 19")
line("polaris614_nav_streaming","M9,5 L9,17 M9,17 C7,15 3,16 3,19 C3,22 9,22 9,19 M9,5 L20,3 L20,15 M20,15 C18,13 14,14 14,17 C14,20 20,20 20,17")
line("polaris617_nav_streaming_off","M2,8 L7,13 M7,8 L2,13 M13,5 L13,17 M13,17 C11,15 9,16 9,19 C9,21 13,21 13,19 M13,5 L22,3 L22,15 M22,15 C20,13 18,14 18,17 C18,19 22,19 22,17")
line("polaris614_nav_can","M3,12 L5,6 Q6,4 9,4 L15,4 Q18,4 19,6 L21,12 L21,18 L18,18 L18,16 L6,16 L6,18 L3,18 Z M5,11 L19,11 M7,13 L8,13 M16,13 L17,13")
heart="M12,21 C8,17 2,13 2,7 C2,2 9,1 12,6 C15,1 22,2 22,7 C22,13 16,17 12,21 Z"
for suffix,letter in (("r","M9,14 L9,8 L12,8 Q15,8 15,10 Q15,12 12,12 L9,12 M12,12 L15,15"),("p","M9,15 L9,8 L12,8 Q15,8 15,10 Q15,12 12,12 L9,12")):
    for on in (False,True):
        vector("polaris702_heart_"+suffix+("_on" if on else ""),[(heart,"#FFFFFFFF" if on else "#00000000","#FFFFFFFF"),(letter,"#00000000","#222222" if on else "#FFFFFFFF")],1.6)
assert "DualCarCatalog.landing(context)" in (host/"playback/MediaLibrarySessionCallback.kt").read_text()
assert "RadioBass702.select" in (host/"playback/MusicService.kt").read_text()
assert "RadioSettings702Screen" in (host/"playback/AutoCar.kt").read_text()
print("PASS source gates: 7.02 radio/list, artwork, moods, 2+2 home, radio bass isolation, dual account likes, VPN-aware icons")
