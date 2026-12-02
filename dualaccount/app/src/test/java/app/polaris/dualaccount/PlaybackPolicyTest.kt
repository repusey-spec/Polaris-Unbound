package app.polaris.dualaccount
import org.junit.Test
import org.junit.Assert.*
class PlaybackPolicyTest {
    @Test fun onlyDirectHttpsAudio(){
        assertTrue(PlaybackPolicy.directAudio("https://rr1.googlevideo.com/videoplayback","audio/webm"))
        assertFalse(PlaybackPolicy.directAudio("http://rr1.googlevideo.com/videoplayback","audio/webm"))
        assertFalse(PlaybackPolicy.directAudio("https://googlevideo.com.example.net/videoplayback","audio/webm"))
        assertFalse(PlaybackPolicy.directAudio("https://rr1.googlevideo.com/videoplayback","video/mp4"))
        assertFalse(PlaybackPolicy.directAudio(null,"audio/mp4"))
        assertFalse(PlaybackPolicy.directAudio("https://a@googlevideo.com/videoplayback","audio/mp4"))
    }
    @Test fun videoIds(){
        assertTrue(PlaybackPolicy.videoId("abcdefghijk"))
        assertFalse(PlaybackPolicy.videoId("abc?secret=1"))
    }
}
