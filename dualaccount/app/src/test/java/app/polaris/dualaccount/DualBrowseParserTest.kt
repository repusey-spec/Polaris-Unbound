package app.polaris.dualaccount
import com.zionhuang.innertube.DualBrowseParser
import org.junit.Test
import org.junit.Assert.*
import kotlinx.coroutines.runBlocking

class DualBrowseParserTest {
    @Test fun multipleShelvesAndTokens(){
        val p=DualBrowseParser.parse("""{"contents":{"sectionListRenderer":{"contents":[{"gridRenderer":{"items":[{"musicTwoRowItemRenderer":{"title":{"runs":[{"text":"First"}]},"navigationEndpoint":{"browseEndpoint":{"browseId":"VLPL1"}}}}],"continuations":[{"nextContinuationData":{"continuation":"a"}}]}},{"musicShelfRenderer":{"contents":[{"musicResponsiveListItemRenderer":{"flexColumns":[{"musicResponsiveListItemFlexColumnRenderer":{"text":{"runs":[{"text":"Second","navigationEndpoint":{"browseEndpoint":{"browseId":"VLPL2"}}}]}}}]}},{"continuationItemRenderer":{"continuationEndpoint":{"continuationCommand":{"token":"b"}}}}]}}]}}}""",true)
        assertTrue(p.recognized)
        assertEquals(listOf("PL1","PL2"),p.rows.map{it.id})
        assertEquals(listOf("a","b"),p.next)
    }
    @Test fun appendSongWithoutSetVideoIdOrThumbnail(){
        val p=DualBrowseParser.parse("""{"onResponseReceivedActions":[{"appendContinuationItemsAction":{"continuationItems":[{"musicResponsiveListItemRenderer":{"playlistItemData":{"videoId":"video_1"},"flexColumns":[{"musicResponsiveListItemFlexColumnRenderer":{"text":{"runs":[{"text":"Song"}]}}}]}},{"continuationItemRenderer":{"continuationEndpoint":{"continuationCommand":{"token":"next"}}}}]}}]}""",false)
        assertEquals("video_1",p.rows.single().id)
        assertEquals(listOf("next"),p.next)
    }
    @Test fun rowPlayEndpointAndDropReasons(){
        val p=DualBrowseParser.parse("""{"contents":{"gridRenderer":{"items":[{"musicTwoRowItemRenderer":{"title":{"runs":[{"text":"My playlist"}]},"thumbnailOverlay":{"musicItemThumbnailOverlayRenderer":{"content":{"musicPlayButtonRenderer":{"playNavigationEndpoint":{"watchPlaylistEndpoint":{"playlistId":"PL123"}}}}}}}},{"musicTwoRowItemRenderer":{"title":{"runs":[{"text":"Album"}]},"navigationEndpoint":{"browseEndpoint":{"browseId":"MPRE123"}}}}]}}}""",true)
        assertEquals(listOf("PL123"),p.rows.map{it.id})
        assertEquals(1,p.dropped)
        assertTrue(p.diagnostics.any{it.contains("dropped album")})
    }
    @Test fun unknownAndEmptyAreDifferent(){
        assertFalse(DualBrowseParser.parse("""{"contents":{}}""",false).recognized)
        assertTrue(DualBrowseParser.parse("""{"continuationContents":{"gridContinuation":{"items":[]}}}""",true).recognized)
    }
    @Test fun stageFailureDoesNotPreventNextStage()=runBlocking {
        val log=mutableListOf<String>()
        val fail=stage<String>("one",log::add){error("failed")}
        val ok=stage("two",log::add){"ok"}
        assertNull(fail.value)
        assertEquals("ok",ok.value)
    }
}
