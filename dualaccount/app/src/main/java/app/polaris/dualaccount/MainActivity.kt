package app.polaris.dualaccount

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.os.Bundle
import android.widget.*
import android.graphics.Color
import kotlinx.coroutines.*

class MainActivity:Activity(){
    private val scope=CoroutineScope(SupervisorJob()+Dispatchers.Main)
    private lateinit var root:LinearLayout
    private lateinit var status:TextView
    private lateinit var run:Button
    private val labels=mutableMapOf<Slot,TextView>()
    private val result=mutableMapOf<Slot,LibraryResult>()
    private val resultIdentity=mutableMapOf<Slot,String>()
    private val views=mutableMapOf<Slot,LinearLayout>()
    private lateinit var mixed:LinearLayout
    private var busy=false
    private val trackCache=linkedMapOf<String,Page<Track>>()
    private fun sourceShown()=getSharedPreferences("dual_display",MODE_PRIVATE).getBoolean("source",false)
    private fun cacheKey(slot:Slot,a:Account,id:String)=slot.name+"|"+a.identity()+"|"+a.dataId.orEmpty()+"|"+id
    private fun keepCache(key:String,p:Page<Track>){
        if(p.items.isEmpty()&&!p.complete)return
        val old=trackCache[key]
        if(old?.complete==true&&!p.complete)return
        trackCache[key]=p
        while(trackCache.size>24)trackCache.remove(trackCache.keys.first())
    }
    private lateinit var playback:EngineBridge
    private lateinit var nowPlaying:TextView
    private fun text(s:String,size:Float=15f)=TextView(this).apply{text=s;textSize=size;setPadding(8,8,8,8)}
    private fun column()=LinearLayout(this).apply{orientation=LinearLayout.VERTICAL}
    private fun button(s:String,click:()->Unit)=Button(this).apply{text=s;setOnClickListener{click()}}
    override fun onCreate(state:Bundle?){
        super.onCreate(state)
        root=column().apply{setPadding(16,16,16,24)}
        val scroll=ScrollView(this).apply{addView(root)}
        root.addView(text("Polaris 7.00 · 듀얼 계정",23f))
        root.addView(text("Polaris 6.37 재생 엔진 · 독립 계정 조회 · 서버 기록/계정 쓰기 차단"))
        nowPlaying=text("재생 서비스 연결 중…",16f)
        root.addView(nowPlaying)
        playback=EngineBridge(this){nowPlaying.text=it}
        val controls=LinearLayout(this)
        controls.addView(button("이전"){playback.previous()},LinearLayout.LayoutParams(0,-2,1f))
        controls.addView(button("재생 / 일시정지"){playback.toggle()},LinearLayout.LayoutParams(0,-2,1f))
        controls.addView(button("다음"){playback.next()},LinearLayout.LayoutParams(0,-2,1f))
        controls.addView(button("중지"){playback.stop()},LinearLayout.LayoutParams(0,-2,1f))
        root.addView(controls)
        root.addView(button("Polaris 본체 화면 / VPN 설정"){
            startActivity(Intent(this,com.dd3boh.outertune.MainActivity::class.java))
        })
        val authButton=button("재생 인증: 계정 없음"){}
        fun labelAuth(){authButton.text="재생 인증: "+(EngineBridge.selected(this)?.label?:"계정 없음")}
        labelAuth()
        authButton.setOnClickListener{
            AlertDialog.Builder(this).setTitle("재생 인증 계정")
                .setMessage("인증이 필요한 음악에만 사용할 별도 재생 세션입니다. 서버 기록 전송은 차단하지만 인증된 요청의 추천 영향은 보장할 수 없습니다.")
                .setPositiveButton("선택"){_,_->
                    AlertDialog.Builder(this).setTitle("재생 인증")
                        .setItems(arrayOf("계정 없음","repusy","paran")){_,which->
                            val selected=when(which){1->Slot.REPUSY;2->Slot.PARAN;else->null}
                            if(selected!=null&&AccountStore.read(this,selected)==null){
                                Toast.makeText(this,"먼저 해당 계정에 로그인하세요.",Toast.LENGTH_SHORT).show()
                            }else{
                                playback.select(selected)
                                labelAuth()
                            }
                        }.setNegativeButton("취소",null).show()
                }.setNegativeButton("취소",null).show()
        }
        root.addView(authButton)
        root.addView(CheckBox(this).apply{
            text="추천곡 출처 표시 (R / P / RP)"
            isChecked=sourceShown()
            setOnCheckedChangeListener{_,checked->
                getSharedPreferences("dual_display",MODE_PRIVATE).edit().putBoolean("source",checked).apply()
                render()
            }
        })
        for(slot in Slot.entries){
            val row=LinearLayout(this)
            val t=text(slot.label+" : 미로그인")
            labels[slot]=t;row.addView(t,LinearLayout.LayoutParams(0,-2,1f))
            row.addView(button("로그인 / 변경"){
                if(!busy)startActivity(Intent(this,if(slot==Slot.REPUSY)RepusyLogin::class.java else ParanLogin::class.java))
            })
            root.addView(row)
            root.addView(button(slot.label+" 채널 선택 / 변경"){
                if(!busy){
                    if(AccountStore.read(this,slot)==null){
                        Toast.makeText(this,"먼저 로그인하세요.",Toast.LENGTH_SHORT).show()
                    }else{
                        startActivity(Intent(this,if(slot==Slot.REPUSY)RepusyLogin::class.java else ParanLogin::class.java)
                            .putExtra(LoginRoute.CHANNEL_MODE,true))
                    }
                }
            })
        }
        run=button("두 계정 동시 조회"){refresh()}
        root.addView(run)
        root.addView(button("로그인·조회 진단 복사"){
            val report=Slot.entries.joinToString("\n\n"){it.label+"\n"+LoginDiagnostics.read(this,it)}+"\n\nplayback 7.00\n"+playback.diagnostics()
            (getSystemService(android.content.Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager)
                .setPrimaryClip(android.content.ClipData.newPlainText("Polaris Login",report))
            Toast.makeText(this,"로그인·조회 진단 복사 완료",Toast.LENGTH_SHORT).show()
        })
        status=text("계정 2개를 로그인하세요.")
        root.addView(status)
        for(slot in Slot.entries){
            root.addView(text(slot.label+" 전체 플리",20f))
            val v=column();views[slot]=v;root.addView(v)
        }
        root.addView(text("추천곡 혼합",20f))
        mixed=column();root.addView(mixed)
        setContentView(scroll)
    }
    override fun onResume(){
        super.onResume()
        for(slot in Slot.entries){
            val a=AccountStore.read(this,slot)
            labels[slot]?.text=slot.label+" : "+(a?.let{it.name+" / "+(it.handle?:it.email.orEmpty())}?:"미로그인")
            if(resultIdentity[slot]!=a?.identity()){
                result.remove(slot);resultIdentity.remove(slot)
            }
        }
        if(!busy)render()
    }
    private fun pageLabel(p:Page<*>)=p.items.size.toString()+"개"+if(p.complete)"" else " (일부/조회 상한)"
    private fun stageLabel(s:Stage<*>?,value:String):String =
        if(s==null)"미조회" else if(s.error!=null) (if(s.value!=null)"이전 결과 / " else "")+"오류 "+s.error else value
    private fun <T> retain(new:Stage<T>,old:Stage<T>?):Stage<T> =
        if(new.value==null && new.error!=null && old?.value!=null) Stage(old.value,new.error) else new
    private fun refresh(){
        if(busy)return
        val accounts=Slot.entries.mapNotNull{s->AccountStore.read(this,s)?.let{s to it}}.toMap()
        if(accounts.isEmpty()){status.text="먼저 로그인하세요.";return}
        if(accounts.size==2&&accounts.values.map{it.identity()}.distinct().size<2){
            status.text="같은 계정이 두 슬롯에 로그인되어 있습니다.";return
        }
        busy=true;run.isEnabled=false;status.text="독립 세션 조회 중…"
        scope.launch{
            try{
                val outcomes=supervisorScope{
                    accounts.map{(slot,account)->async(Dispatchers.IO){
                        val log:(String)->Unit={LoginDiagnostics.add(this@MainActivity,slot,"query 7.00 "+it)}
                        log("begin")
                        val lib=Library(account,log)
                        try{
                            val identity=stage("identity",log){lib.validate()}
                            if(identity.value==null)Triple(slot,null,identity.error)
                            else {
                                val playlists=stage("playlists",log){lib.playlists()}
                                val likes=stage("likes",log){lib.songs("LM")}
                                val picks=stage("picks",log){lib.picks()}
                                log("done")
                                Triple(slot,LibraryResult(identity.value,playlists,likes,picks),null)
                            }
                        }finally{lib.close()}
                    }}.awaitAll()
                }
                val lines=mutableListOf<String>()
                for((slot,r,error) in outcomes){
                    if(r!=null){
                        val old=result[slot]?.takeIf{resultIdentity[slot]==accounts.getValue(slot).identity()}
                        val merged=r.copy(playlists=retain(r.playlists,old?.playlists),likes=retain(r.likes,old?.likes),picks=retain(r.picks,old?.picks))
                        result[slot]=merged;resultIdentity[slot]=accounts.getValue(slot).identity()
                        lines.add(slot.label+" / 플리 "+stageLabel(merged.playlists,merged.playlists.value?.let(::pageLabel).orEmpty())+
                            " / 좋아요 "+stageLabel(merged.likes,merged.likes.value?.let(::pageLabel).orEmpty())+
                            " / 추천 "+stageLabel(merged.picks,merged.picks.value?.first?.let(::pageLabel).orEmpty()))
                    }else{
                        result.remove(slot);resultIdentity.remove(slot)
                        lines.add(slot.label+" 계정 확인 실패: "+error)
                    }
                }
                status.text=lines.joinToString("\n")
                render()
            }finally{busy=false;run.isEnabled=true}
        }
    }
    private fun render(){
        for(slot in Slot.entries){
            val box=views[slot]?:continue;box.removeAllViews()
            val r=result[slot]
            if(r==null){box.addView(text("조회 결과 없음"));continue}
            val likes=r.likes.value
            val playlists=r.playlists.value
            box.addView(text("플리 "+stageLabel(r.playlists,playlists?.let(::pageLabel).orEmpty())+
                " / 좋아요 "+stageLabel(r.likes,likes?.let(::pageLabel).orEmpty())))
            val all=(listOfNotNull(likes?.let{Playlist("LM","좋아요 표시한 음악",pageLabel(it))})+
                playlists?.items.orEmpty().filter{it.id!="LM"}).distinctBy{it.id}
            for(pair in all.chunked(2)){
                val row=LinearLayout(this)
                for(pl in pair){
                    val tile=button(pl.title+"\n"+pl.count){if(pl.id=="LM"&&likes!=null)showTracks(pl.title,likes)else open(slot,pl)}
                    tile.isAllCaps=false
                    row.addView(tile,LinearLayout.LayoutParams(0, -2,1f))
                }
                if(pair.size==1)row.addView(text(""),LinearLayout.LayoutParams(0,-2,1f))
                box.addView(row)
            }
            val picks=r.picks.value
            box.addView(text("추천 "+stageLabel(r.picks,picks?.let{it.second+" / "+pageLabel(it.first)}.orEmpty())))
            if(picks!=null)box.addView(button(slot.label+" 추천곡 보기"){showTracks("추천곡",picks.first)})
        }
        mixed.removeAllViews()
        val a=result[Slot.REPUSY]?.picks?.value?.first?.items.orEmpty()
        val b=result[Slot.PARAN]?.picks?.value?.first?.items.orEmpty()
        val tracks=mix(a,b)
        mixed.addView(text("혼합 "+tracks.size+"곡 (A "+a.size+" / B "+b.size+")"))
        val ai=a.map{it.id}.toHashSet();val bi=b.map{it.id}.toHashSet()
        for((i,t) in tracks.withIndex()){
            val marker=if(t.id in ai&&t.id in bi)"RP" else if(t.id in ai)"R" else "P"
            val row=LinearLayout(this).apply{gravity=android.view.Gravity.CENTER_VERTICAL}
            if(sourceShown()){
                val badge=text(marker,11f).apply{
                    gravity=android.view.Gravity.CENTER
                    val bg=android.graphics.drawable.GradientDrawable().apply{
                        shape=android.graphics.drawable.GradientDrawable.OVAL
                        setColor(android.graphics.Color.TRANSPARENT)
                        setStroke(1,android.graphics.Color.GRAY)
                    }
                    background=bg
                    setPadding(0,0,0,0)
                }
                val px=(26*resources.displayMetrics.density).toInt()
                row.addView(badge,LinearLayout.LayoutParams(px,px))
            }
            row.addView(button(t.title+" · "+t.artist){playback.play(tracks,i)}.apply{isAllCaps=false},LinearLayout.LayoutParams(0,-2,1f))
            mixed.addView(row)
        }
    }
    private fun showTracks(title:String,page:Page<Track>){
        val items=page.items.mapIndexed{i,t->(i+1).toString()+". "+t.title+" · "+t.artist}.toTypedArray()
        AlertDialog.Builder(this).setTitle(title+" / "+pageLabel(page))
            .setItems(items){_,which->playback.play(page.items,which)}.setPositiveButton("닫기",null).show()
    }
    private fun open(slot:Slot,pl:Playlist){
        if(busy)return
        val a=AccountStore.read(this,slot)?:return
        val key=cacheKey(slot,a,pl.id)
        var visible=trackCache[key]?:Page<Track>(emptyList(),false)
        val adapter=ArrayAdapter<String>(this,android.R.layout.simple_list_item_1)
        val list=ListView(this).apply{this.adapter=adapter}
        val dlg=AlertDialog.Builder(this).setTitle(pl.title+" / 조회 중…")
            .setView(list).setPositiveButton("닫기",null).create()
        fun display(p:Page<Track>,loading:Boolean){
            visible=p
            adapter.clear();adapter.addAll(p.items.mapIndexed{i,t->"${i+1}. ${t.title} · ${t.artist}"})
            dlg.setTitle(pl.title+" / "+pageLabel(p)+if(loading)" · 갱신 중" else "")
        }
        list.setOnItemClickListener{_,_,which,_->
            if(which in visible.items.indices){playback.play(visible.items,which);dlg.dismiss()}
        }
        dlg.show();display(visible,true)
        busy=true;run.isEnabled=false;status.text=pl.title+" 조회 중…"
        scope.launch{
            try{
                val songs=withContext(Dispatchers.IO){
                    Library(a){LoginDiagnostics.add(this@MainActivity,slot,"query 7.00 "+it)}.use{
                        it.validate()
                        it.songs(pl.id){p->withContext(Dispatchers.Main){
                            if(AccountStore.read(this@MainActivity,slot)?.identity()==a.identity()&&AccountStore.read(this@MainActivity,slot)?.dataId==a.dataId){
                                keepCache(key,p)
                                if(dlg.isShowing&&(visible.items.isEmpty()||!visible.complete))display(p,true)
                            }
                        }}
                    }
                }
                val current=AccountStore.read(this@MainActivity,slot)
                if(current?.identity()==a.identity()&&current.dataId==a.dataId){
                    keepCache(key,songs)
                    val final=trackCache[key]?:songs
                    status.text=pl.title+" / "+pageLabel(final)
                    if(dlg.isShowing)display(final,false)
                }else if(dlg.isShowing)dlg.dismiss()
            }catch(e:CancellationException){
                if(e is TimeoutCancellationException){status.text="조회 시간 초과";if(dlg.isShowing)display(visible,false)}else throw e
            }catch(e:Exception){status.text="플리 조회 실패: "+e.javaClass.simpleName;if(dlg.isShowing)display(visible,false)}
            finally{busy=false;run.isEnabled=true}
        }
    }
    override fun onDestroy(){if(::playback.isInitialized)playback.release();scope.cancel();super.onDestroy()}
}
