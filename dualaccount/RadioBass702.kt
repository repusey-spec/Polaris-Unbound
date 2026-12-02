package com.dd3boh.outertune.polaris

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import com.dd3boh.outertune.playback.EqualizerAudioProcessor

object RadioBass702 {
    enum class Level(val label:String,val step:Int){
        OFF("오프",0),STRONG("강",3),MEDIUM("중",2),WEAK("약",1);
        fun next()=entries[(ordinal+1)%entries.size]
        fun gains()=listOf(-2f,-2f,-2f,-1f,0f,0f,0f,0f,0f,0f).map{if(step==0)0f else it*step}
    }
    val changes=MutableStateFlow(0L)
    private fun prefs(ctx:Context)=ctx.getSharedPreferences("polaris_radio_bass_702",Context.MODE_PRIVATE)
    fun read(ctx:Context)=Level.entries.firstOrNull{it.name==prefs(ctx).getString("level","OFF")}?:Level.OFF
    fun cycle(ctx:Context):Level=read(ctx).next().also{prefs(ctx).edit().putString("level",it.name).apply();changes.value++}
    fun select(isRadio:Boolean,level:Level,music:EqualizerAudioProcessor.Settings)=
        if(!isRadio)music else if(level==Level.OFF)EqualizerAudioProcessor.Settings.OFF else EqualizerAudioProcessor.Settings(true,level.gains())
}
