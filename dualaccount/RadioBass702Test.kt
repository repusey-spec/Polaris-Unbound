package com.dd3boh.outertune.polaris
import org.junit.Test
import org.junit.Assert.*
import com.dd3boh.outertune.playback.EqualizerAudioProcessor
class RadioBass702Test {
    @Test fun cycleAndIsolation(){
        val off=RadioBass702.Level.OFF
        assertEquals(RadioBass702.Level.STRONG,off.next())
        assertEquals(RadioBass702.Level.MEDIUM,off.next().next())
        assertEquals(RadioBass702.Level.WEAK,off.next().next().next())
        assertEquals(off,off.next().next().next().next())
        assertEquals(listOf(-6f,-6f,-6f,-3f,0f,0f,0f,0f,0f,0f),off.next().gains())
        assertEquals(listOf(-2f,-2f,-2f,-1f,0f,0f,0f,0f,0f,0f),RadioBass702.Level.WEAK.gains())
        val original=EqualizerAudioProcessor.Settings(true,List(10){1f})
        assertSame(original,RadioBass702.select(false,RadioBass702.Level.STRONG,original))
        assertTrue(RadioBass702.select(true,off,original).isFlat)
    }
}
