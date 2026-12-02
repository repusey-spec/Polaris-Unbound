package app.polaris.dualaccount

import android.content.Context
import android.content.Intent
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.res.painterResource
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.dd3boh.outertune.LocalPlayerAwareWindowInsets
import com.dd3boh.outertune.R
import com.dd3boh.outertune.models.MediaMetadata
import com.dd3boh.outertune.playback.PlayerConnection
import com.dd3boh.outertune.playback.queues.ListQueue
import kotlinx.coroutines.*

private data class SlotView701(val key:String,val playlists:Page<Playlist>?,val likes:Page<Track>?,val picks:Page<Track>?,val error:String?=null)
private data class OpenList701(val title:String,val tracks:List<Track>,val loading:Boolean=false,val complete:Boolean=true)
private object PhoneCache701 {
    val library=linkedMapOf<String,SlotView701>()
    val tracks=linkedMapOf<String,Page<Track>>()
    fun <T> put(map:MutableMap<String,T>,key:String,value:T){
        map[key]=value
        while(map.size>32)map.remove(map.keys.first())
    }
}
private fun slotKey701(slot:Slot,a:Account)=slot.name+"|"+a.identity()+"|"+a.dataId.orEmpty()
private fun native701(t:Track)=MediaMetadata(id=t.id,title=t.title,
    artists=listOf(MediaMetadata.Artist(null,t.artist)),duration=-1,genre=null,
    thumbnailUrl="https://i.ytimg.com/vi/"+t.id+"/hqdefault.jpg")

@Composable
fun PolarisStreaming701(connection:PlayerConnection?,openLibrary:()->Unit,openSettings:()->Unit){
    val context=LocalContext.current
    val lifecycle=LocalLifecycleOwner.current
    val scope=rememberCoroutineScope()
    var revision by remember{mutableIntStateOf(0)}
    var views by remember{mutableStateOf<Map<Slot,SlotView701>>(emptyMap())}
    var active by remember{mutableStateOf<OpenList701?>(null)}
    var activeSlot by remember{mutableStateOf<Slot?>(null)}
    var job by remember{mutableStateOf<Job?>(null)}
    var busy by remember{mutableStateOf(false)}
    var sourceShown by remember{mutableStateOf(false)}
    var message by remember{mutableStateOf("")}
    fun close(){job?.cancel();job=null;active=null;activeSlot=null}
    DisposableEffect(lifecycle){
        val observer=LifecycleEventObserver{_,e->if(e==Lifecycle.Event.ON_RESUME)revision++}
        lifecycle.lifecycle.addObserver(observer)
        onDispose{lifecycle.lifecycle.removeObserver(observer)}
    }
    BackHandler(enabled=active!=null||activeSlot!=null){if(active!=null){job?.cancel();active=null}else close()}
    LaunchedEffect(revision){
        sourceShown=context.getSharedPreferences("dual_display",Context.MODE_PRIVATE).getBoolean("source",false)
        val accounts=withContext(Dispatchers.IO){Slot.entries.mapNotNull{s->AccountStore.read(context,s)?.let{s to it}}.toMap()}
        views=accounts.mapNotNull{(s,a)->PhoneCache701.library[slotKey701(s,a)]?.let{s to it}}.toMap()
        if(accounts.isEmpty()){busy=false;return@LaunchedEffect}
        busy=true
        try{
            supervisorScope{
                accounts.map{(slot,a)->launch{
                    val key=slotKey701(slot,a)
                    val old=PhoneCache701.library[key]
                    val result=withContext(Dispatchers.IO){
                        try{
                            Library(a).use{lib->
                                lib.validate()
                                val lists=stage("playlists",{}){lib.playlists()}
                                val likes=stage("likes",{}){lib.songs("LM")}
                                val picks=stage("picks",{}){lib.picks().first}
                                SlotView701(key,lists.value?:old?.playlists,likes.value?:old?.likes,picks.value?:old?.picks,
                                    listOfNotNull(lists.error,likes.error,picks.error).takeIf{it.isNotEmpty()}?.joinToString())
                            }
                        }catch(e:CancellationException){throw e}catch(e:Exception){
                            old?.copy(error=e.javaClass.simpleName)?:SlotView701(key,null,null,null,e.javaClass.simpleName)
                        }
                    }
                    val current=AccountStore.read(context,slot)
                    if(current!=null&&slotKey701(slot,current)==key){
                        PhoneCache701.put(PhoneCache701.library,key,result)
                        views=views+(slot to result)
                    }
                }}.joinAll()
            }
        }finally{busy=false}
    }
    fun play(tracks:List<Track>,index:Int,title:String){
        if(index !in tracks.indices)return
        if(connection==null){message="재생 서비스 연결 중입니다.";return}
        EngineBridge.applyAuth(context)
        connection.playQueue(ListQueue(title=title,items=tracks.map(::native701),startIndex=index,songPicked=true),replace=true,title=title)
        message=""
    }
    fun openPlaylist(slot:Slot,pl:Playlist){
        val a=AccountStore.read(context,slot)?:return
        val key=slotKey701(slot,a)+"|"+pl.id
        job?.cancel()
        val saved=PhoneCache701.tracks[key]
        active=OpenList701(pl.title,saved?.items.orEmpty(),true,saved?.complete?:false)
        job=scope.launch{
            try{
                val final=withContext(Dispatchers.IO){
                    Library(a).use{lib->
                        lib.validate()
                        lib.songs(pl.id){page->
                            withContext(Dispatchers.Main){
                                val now=AccountStore.read(context,slot)
                                if(now!=null&&slotKey701(slot,now)==slotKey701(slot,a)){
                                    val old=PhoneCache701.tracks[key]
                                    if(old?.complete!=true||page.complete)PhoneCache701.put(PhoneCache701.tracks,key,page)
                                    val shown=PhoneCache701.tracks[key]?:page
                                    active=OpenList701(pl.title,shown.items,true,shown.complete)
                                }
                            }
                        }
                    }
                }
                val current=AccountStore.read(context,slot)
                if(current!=null&&slotKey701(slot,current)==slotKey701(slot,a)){
                    val old=PhoneCache701.tracks[key]
                    if(old?.complete!=true||final.complete)PhoneCache701.put(PhoneCache701.tracks,key,final)
                    val shown=PhoneCache701.tracks[key]?:final
                    active=OpenList701(pl.title,shown.items,false,shown.complete)
                }else active=null
            }catch(e:CancellationException){throw e}catch(e:Exception){
                active=active?.copy(loading=false,complete=false)
                message="목록 조회 오류: "+e.javaClass.simpleName
            }
        }
    }
    val a=views[Slot.REPUSY]?.picks?.items.orEmpty()
    val b=views[Slot.PARAN]?.picks?.items.orEmpty()
    val combined=mix(a,b)
    val ai=a.map{it.id}.toHashSet();val bi=b.map{it.id}.toHashSet()
    val ra=views[Slot.REPUSY]?.likes?.items.orEmpty()
    val pa=views[Slot.PARAN]?.likes?.items.orEmpty()
    val opened=active
    val slot=activeSlot
    LazyColumn(
        modifier=Modifier.fillMaxSize(),
        contentPadding=PaddingValues(start=14.dp,end=14.dp,top=12.dp,bottom=150.dp),
        verticalArrangement=Arrangement.spacedBy(8.dp)
    ){
        if(opened!=null){
            item{
                Row(verticalAlignment=Alignment.CenterVertically){
                    TextButton(onClick={job?.cancel();active=null}){Text("‹ 뒤로")}
                    Text(opened.title,style=MaterialTheme.typography.titleLarge,modifier=Modifier.weight(1f),maxLines=2)
                }
                Text(opened.tracks.size.toString()+"곡"+if(opened.loading)" · 갱신 중" else if(!opened.complete)" · 일부 조회" else "",style=MaterialTheme.typography.bodySmall)
                if(opened.loading)LinearProgressIndicator(Modifier.fillMaxWidth())
            }
            itemsIndexed(opened.tracks){i,t->SongRow701(t,null){play(opened.tracks,i,opened.title)}}
        }else if(slot!=null){
            item{
                Row(verticalAlignment=Alignment.CenterVertically){
                    TextButton(onClick={close()}){Text("‹ 뒤로")}
                    Text(slot.label+" 플레이리스트",style=MaterialTheme.typography.titleLarge)
                }
            }
            val list=views[slot]?.playlists?.items.orEmpty().filter{it.id!="LM"}
            val likes=views[slot]?.likes
            item{Tile701("좋아요",likes?.let{it.items.size.toString()+"곡"}?:"미조회",true,Modifier.fillMaxWidth()){
                if(likes!=null)active=OpenList701(slot.label+" 좋아요",likes.items,false,likes.complete)
            }}
            items(list.chunked(2).size){rowIndex->
                val pair=list.chunked(2)[rowIndex]
                Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(8.dp)){
                    pair.forEach{pl->Tile701(pl.title,pl.count,false,Modifier.weight(1f)){openPlaylist(slot,pl)}}
                    if(pair.size==1)Spacer(Modifier.weight(1f))
                }
            }
            if(busy)item{LinearProgressIndicator(Modifier.fillMaxWidth())}
        }else{
            item{
                Row(verticalAlignment=Alignment.CenterVertically){
                    Text("스트리밍",style=MaterialTheme.typography.headlineSmall,modifier=Modifier.weight(1f))
                    TextButton(onClick={revision++}){Text("갱신")}
                    TextButton(onClick=openSettings){Text("설정")}
                }
                if(busy)LinearProgressIndicator(Modifier.fillMaxWidth())
                if(views.isEmpty()&&!busy){
                    Text("두 계정에 로그인하면 플레이리스트와 추천곡이 표시됩니다.",style=MaterialTheme.typography.bodyMedium)
                    TextButton(onClick={context.startActivity(Intent(context,MainActivity::class.java))}){Text("계정 연결")}
                }
            }
            item{
                Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(8.dp)){
                    Slot.entries.forEach{s->
                        val v=views[s]
                        Tile701(s.label+" playlist",v?.playlists?.items?.count{it.id!="LM"}?.let{"$it 개"}?:"계정 연결",false,Modifier.weight(1f)){
                            if(AccountStore.read(context,s)==null)context.startActivity(Intent(context,MainActivity::class.java))
                            else activeSlot=s
                        }
                    }
                }
            }
            item{
                Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(8.dp)){
                    Slot.entries.forEach{s->
                        val likes=views[s]?.likes
                        Tile701(s.label+" 좋아요",likes?.let{it.items.size.toString()+"곡"}?:"미조회",true,Modifier.weight(1f)){
                            if(likes!=null)active=OpenList701(s.label+" 좋아요",likes.items,false,likes.complete)
                            else if(AccountStore.read(context,s)==null)context.startActivity(Intent(context,MainActivity::class.java))
                            else message="계정별 목록을 조회 중입니다."
                        }
                    }
                }
            }
            item{
                Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(8.dp)){
                    Tile701("통합 좋아요",mix(ra,pa).size.toString()+"곡",true,Modifier.weight(1f)){
                        active=OpenList701("통합 좋아요",mix(ra,pa),false,
                            views[Slot.REPUSY]?.likes?.complete==true&&views[Slot.PARAN]?.likes?.complete==true)
                    }
                    Tile701("다운로드 / 보관함","기존 음악 보관함",false,Modifier.weight(1f),openLibrary)
                }
            }
            item{
                Row(verticalAlignment=Alignment.CenterVertically){
                    Text("Recommendations",style=MaterialTheme.typography.titleLarge,modifier=Modifier.weight(1f))
                    Text(combined.size.toString()+"곡",style=MaterialTheme.typography.labelMedium)
                }
                views.values.mapNotNull{it.error}.distinct().forEach{Text("조회 일부 실패: "+it,style=MaterialTheme.typography.bodySmall)}
            }
            itemsIndexed(combined){i,t->
                val badge=if(!sourceShown)null else if(t.id in ai&&t.id in bi)"RP" else if(t.id in ai)"R" else "P"
                SongRow701(t,badge){play(combined,i,"혼합 추천곡")}
            }
        }
        if(message.isNotEmpty())item{Text(message,color=MaterialTheme.colorScheme.error)}
    }
}
@Composable private fun Tile701(title:String,subtitle:String,heart:Boolean,modifier:Modifier=Modifier,onClick:()->Unit){
    ElevatedCard(onClick=onClick,modifier=modifier.heightIn(min=104.dp)){
        Column(Modifier.fillMaxWidth().padding(14.dp),verticalArrangement=Arrangement.spacedBy(6.dp)){
            Icon(painterResource(if(heart)R.drawable.favorite else R.drawable.queue_music),null,Modifier.size(26.dp))
            Text(title,style=MaterialTheme.typography.titleMedium,maxLines=2,overflow=TextOverflow.Ellipsis)
            Text(subtitle,style=MaterialTheme.typography.bodySmall,maxLines=1,overflow=TextOverflow.Ellipsis)
        }
    }
}
@Composable private fun SongRow701(t:Track,source:String?,onClick:()->Unit){
    Row(Modifier.fillMaxWidth().clickable(onClick=onClick).padding(vertical=8.dp),verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(12.dp)){
        Surface(shape=MaterialTheme.shapes.small,color=MaterialTheme.colorScheme.surfaceVariant,modifier=Modifier.size(46.dp)){
            Box(contentAlignment=Alignment.Center){Icon(painterResource(R.drawable.music_note),null,Modifier.size(23.dp))}
        }
        Column(Modifier.weight(1f)){
            Text(t.title,maxLines=1,overflow=TextOverflow.Ellipsis,style=MaterialTheme.typography.bodyLarge)
            Text(t.artist,maxLines=1,overflow=TextOverflow.Ellipsis,style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.onSurfaceVariant)
        }
        if(source!=null)Surface(shape=CircleShape,border=BorderStroke(1.dp,MaterialTheme.colorScheme.onSurfaceVariant),modifier=Modifier.size(28.dp)){
            Box(contentAlignment=Alignment.Center){Text(if(source=="RP")"ⓇⓅ" else if(source=="R")"Ⓡ" else "Ⓟ",color=if(source=="P")androidx.compose.ui.graphics.Color(0xFFB77B47) else androidx.compose.ui.graphics.Color(0xFF4D9CE6),style=MaterialTheme.typography.labelSmall)}
        }
        Icon(painterResource(R.drawable.play),null,Modifier.size(24.dp))
    }
}
