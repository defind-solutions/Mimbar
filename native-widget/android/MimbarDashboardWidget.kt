package bn.defind.mimbar.widget

import android.content.Context
import androidx.compose.runtime.Composable
import androidx.glance.GlanceId
import androidx.glance.GlanceModifier
import androidx.glance.appwidget.GlanceAppWidget
import androidx.glance.appwidget.provideContent
import androidx.glance.background
import androidx.glance.layout.Alignment
import androidx.glance.layout.Column
import androidx.glance.layout.Row
import androidx.glance.layout.Spacer
import androidx.glance.layout.fillMaxSize
import androidx.glance.layout.fillMaxWidth
import androidx.glance.layout.padding
import androidx.glance.layout.width
import androidx.glance.text.Text
import androidx.glance.text.TextStyle
import androidx.glance.unit.ColorProvider
import androidx.glance.unit.dp
import androidx.glance.unit.sp
import androidx.glance.action.clickable
import androidx.glance.appwidget.action.actionStartActivity
import android.content.Intent
import android.net.Uri
import androidx.glance.action.actionParametersOf
import androidx.glance.action.ActionParameters

// Rendering starter. The native host must persist the shared widget-state JSON
// into Glance/DataStore and request an update after a successful sync.
class MimbarDashboardWidget : GlanceAppWidget() {
    override suspend fun provideGlance(context: Context, id: GlanceId) {
        provideContent {
            val deepLink = "https://defind-solutions.github.io/Mimbar/"
            Column(
                modifier = GlanceModifier.fillMaxSize()
                    .background(androidx.glance.unit.Color(0xFF123E2E))
                    .padding(16.dp),
                verticalAlignment = Alignment.Vertical.Top
            ) {
                Row(modifier = GlanceModifier.fillMaxWidth()) {
                    Text("MIMBAR", style = TextStyle(color = ColorProvider(androidx.glance.unit.Color(0xFFFFFFFF)), fontSize = 18.sp))
                    Spacer(GlanceModifier.defaultWeight())
                    Text("BRUNEI", style = TextStyle(color = ColorProvider(androidx.glance.unit.Color(0xFFE8D49B)), fontSize = 10.sp))
                }
                Text("Jadual solat rasmi Brunei", style = TextStyle(color = ColorProvider(androidx.glance.unit.Color(0xFFDCEBDD)), fontSize = 12.sp))
                Text("Buka MIMBAR untuk menyegerakkan waktu solat", style = TextStyle(color = ColorProvider(androidx.glance.unit.Color(0xFFFFFFFF)), fontSize = 14.sp))
                Spacer(GlanceModifier.defaultWeight())
                Row(modifier = GlanceModifier.fillMaxWidth()) {
                    listOf("Kiblat", "Radio", "Masjid", "Live", "Hadis", "Program").forEach { label ->
                        Text(label, modifier = GlanceModifier.defaultWeight().clickable(
                            actionStartActivity(Intent(Intent.ACTION_VIEW, Uri.parse(deepLink)))
                        ), style = TextStyle(color = ColorProvider(androidx.glance.unit.Color(0xFFE8D49B)), fontSize = 10.sp))
                    }
                }
            }
        }
    }
}
