package ar.com.monittour.central.ui

import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.pm.ShortcutInfoCompat
import androidx.core.content.pm.ShortcutManagerCompat
import androidx.core.graphics.drawable.IconCompat
import ar.com.monittour.central.BuildConfig
import ar.com.monittour.central.MainActivity
import ar.com.monittour.central.R
import ar.com.monittour.central.SessionStore
import androidx.compose.ui.platform.LocalContext
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.net.URL

val MonitGreen = Color(0xFF22C55E)
val MonitGreenDark = Color(0xFF16A34A)
val MonitAmber = Color(0xFFF59E0B)
val MonitRed = Color(0xFFEF4444)
val MonitBlue = Color(0xFF38BDF8)

val BrandPresetColors = listOf(
    "#22C55E" to "Esmeralda",
    "#38BDF8" to "Celeste",
    "#6366F1" to "Índigo",
    "#F59E0B" to "Ámbar",
    "#EC4899" to "Magenta",
    "#14B8A6" to "Turquesa"
)

fun parseHexColor(hex: String?, fallback: Color = MonitGreen): Color {
    if (hex.isNullOrBlank()) return fallback
    return try {
        Color(android.graphics.Color.parseColor(hex.trim()))
    } catch (_: Exception) {
        fallback
    }
}

@Composable
fun MoveFlowTheme(
    darkTheme: Boolean,
    accentHex: String = "#22C55E",
    content: @Composable () -> Unit
) {
    val accent = parseHexColor(accentHex, if (darkTheme) MonitGreen else MonitGreenDark)
    // Contraste WCAG automático según luminancia del color de marca blanca
    val onAccent = if (accent.luminance() > 0.42f) Color(0xFF042411) else Color.White
    val container = if (darkTheme) accent.copy(alpha = 0.22f) else accent.copy(alpha = 0.14f)
    val onContainer = if (darkTheme) Color.White else Color(0xFF0F172A)

    val scheme = if (darkTheme) {
        darkColorScheme(
            primary = accent,
            onPrimary = onAccent,
            primaryContainer = container,
            onPrimaryContainer = onContainer,
            secondary = MonitBlue,
            onSecondary = Color(0xFF082F49),
            secondaryContainer = container,
            onSecondaryContainer = accent,
            background = Color(0xFF0B1120),
            onBackground = Color(0xFFF8FAFC),
            surface = Color(0xFF131C31),
            onSurface = Color(0xFFF8FAFC),
            surfaceVariant = Color(0xFF19243D),
            onSurfaceVariant = Color(0xFF94A3B8),
            outline = Color(0xFF29354F),
            error = MonitRed,
            onError = Color.White
        )
    } else {
        lightColorScheme(
            primary = accent,
            onPrimary = onAccent,
            primaryContainer = container,
            onPrimaryContainer = onContainer,
            secondary = Color(0xFF0284C7),
            onSecondary = Color.White,
            secondaryContainer = container,
            onSecondaryContainer = accent,
            background = Color(0xFFF4F6FA),
            onBackground = Color(0xFF0F172A),
            surface = Color(0xFFFFFFFF),
            onSurface = Color(0xFF0F172A),
            surfaceVariant = Color(0xFFE9EEF5),
            onSurfaceVariant = Color(0xFF475569),
            outline = Color(0xFFCBD5E1),
            error = Color(0xFFDC2626),
            onError = Color.White
        )
    }

    MaterialTheme(colorScheme = scheme, content = content)
}

object LogoBitmapCache {
    private val cache = mutableMapOf<String, Bitmap>()
    fun get(url: String): Bitmap? = cache[url]
    fun put(url: String, bmp: Bitmap) { cache[url] = bmp }
}

@Composable
fun BrandLogoBox(
    companyName: String,
    logoUrl: String?,
    size: Dp = 36.dp,
    cornerRadius: Dp = 10.dp
) {
    val ctx = LocalContext.current
    val base = remember(ctx) { SessionStore(ctx).serverUrl }
    val fullUrl = remember(logoUrl, base) {
        if (logoUrl.isNullOrBlank()) null
        else if (logoUrl.startsWith("http")) logoUrl
        else "$base$logoUrl"
    }
    var bitmap by remember(fullUrl) { mutableStateOf(fullUrl?.let { LogoBitmapCache.get(it) }) }

    LaunchedEffect(fullUrl) {
        if (fullUrl != null && bitmap == null) {
            val loaded = withContext(Dispatchers.IO) {
                runCatching {
                    URL(fullUrl).openStream().use { BitmapFactory.decodeStream(it) }
                }.getOrNull()
            }
            if (loaded != null) {
                LogoBitmapCache.put(fullUrl, loaded)
                bitmap = loaded
            }
        }
    }

    val shape = RoundedCornerShape(cornerRadius)
    if (bitmap != null) {
        Image(
            bitmap = bitmap!!.asImageBitmap(),
            contentDescription = companyName,
            contentScale = ContentScale.Crop,
            modifier = Modifier
                .size(size)
                .clip(shape)
        )
    } else {
        val words = companyName.split(" ").filter { it.isNotBlank() }
        val initials = when {
            words.size >= 2 -> words.take(2).joinToString("") { it.first().uppercase() }
            words.size == 1 -> {
                val w = words.first()
                val uppers = w.filter { it.isUpperCase() }
                if (uppers.length >= 2) uppers.take(2) else w.take(2).uppercase()
            }
            else -> "MF"
        }
        Box(
            modifier = Modifier
                .size(size)
                .background(MaterialTheme.colorScheme.primary, shape),
            contentAlignment = Alignment.Center
        ) {
            Text(
                initials,
                color = MaterialTheme.colorScheme.onPrimary,
                fontWeight = FontWeight.ExtraBold,
                fontSize = (size.value * 0.36f).sp
            )
        }
    }
}

suspend fun requestBrandedHomeShortcut(
    context: Context,
    companyName: String,
    logoUrl: String?
): Boolean {
    if (!ShortcutManagerCompat.isRequestPinShortcutSupported(context)) return false
    val base = SessionStore(context).serverUrl
    val fullUrl = when {
        logoUrl.isNullOrBlank() -> null
        logoUrl.startsWith("http") -> logoUrl
        else -> "$base$logoUrl"
    }
    val bmp: Bitmap? = if (fullUrl != null) {
        LogoBitmapCache.get(fullUrl) ?: withContext(Dispatchers.IO) {
            runCatching { URL(fullUrl).openStream().use { BitmapFactory.decodeStream(it) } }.getOrNull()
        }
    } else null

    val icon = if (bmp != null) {
        IconCompat.createWithBitmap(bmp)
    } else {
        IconCompat.createWithResource(context, R.mipmap.ic_launcher)
    }

    val intent = Intent(context, MainActivity::class.java).apply {
        action = Intent.ACTION_MAIN
    }
    val shortcut = ShortcutInfoCompat.Builder(context, "brand_${companyName.lowercase().hashCode()}")
        .setShortLabel(companyName.take(24))
        .setLongLabel(companyName)
        .setIcon(icon)
        .setIntent(intent)
        .build()

    return ShortcutManagerCompat.requestPinShortcut(context, shortcut, null)
}

/**
 * Barra segmentada simétrica de ancho completo (ej. 3 columnas 33/33/33 o 4 columnas 25/25/25/25).
 */
@Composable
fun SegmentedBar(
    items: List<Pair<String, String>>,
    selectedId: String,
    onSelect: (String) -> Unit,
    modifier: Modifier = Modifier
) {
    Surface(
        modifier = modifier.fillMaxWidth(),
        shape = RoundedCornerShape(12.dp),
        color = MaterialTheme.colorScheme.surfaceVariant,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline.copy(alpha = 0.6f))
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(4.dp),
            horizontalArrangement = Arrangement.spacedBy(4.dp)
        ) {
            items.forEach { (id, label) ->
                val active = id == selectedId
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .heightIn(min = 38.dp)
                        .clip(RoundedCornerShape(9.dp))
                        .background(if (active) MaterialTheme.colorScheme.primary else Color.Transparent)
                        .clickable { onSelect(id) }
                        .padding(horizontal = 4.dp, vertical = 6.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = label,
                        color = if (active) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurfaceVariant,
                        fontWeight = if (active) FontWeight.Bold else FontWeight.Medium,
                        fontSize = 11.5.sp,
                        lineHeight = 14.sp,
                        textAlign = TextAlign.Center
                    )
                }
            }
        }
    }
}

/**
 * Tarjeta estándar de MoveFlow: siempre fillMaxWidth(), borde sutil uniforme y radio 16dp.
 */
@Composable
fun MoveFlowCard(
    modifier: Modifier = Modifier,
    content: @Composable ColumnScope.() -> Unit
) {
    Card(
        modifier = modifier.fillMaxWidth(),
        shape = RoundedCornerShape(16.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline.copy(alpha = 0.55f))
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
            content = content
        )
    }
}

/**
 * Estado vacío centrado y simétrico con círculo suave del color de marca.
 */
@Composable
fun EmptyStateView(
    icon: ImageVector,
    title: String,
    subtitle: String,
    actionLabel: String? = null,
    onAction: (() -> Unit)? = null
) {
    Box(
        modifier = Modifier
            .fillMaxSize()
            .padding(32.dp),
        contentAlignment = Alignment.Center
    ) {
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Box(
                modifier = Modifier
                    .size(72.dp)
                    .background(MaterialTheme.colorScheme.primaryContainer, CircleShape),
                contentAlignment = Alignment.Center
            ) {
                Icon(
                    imageVector = icon,
                    contentDescription = null,
                    tint = MaterialTheme.colorScheme.primary,
                    modifier = Modifier.size(34.dp)
                )
            }
            Text(title, fontWeight = FontWeight.Bold, fontSize = 18.sp, textAlign = TextAlign.Center)
            Text(
                subtitle,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                fontSize = 14.sp,
                textAlign = TextAlign.Center
            )
            if (actionLabel != null && onAction != null) {
                Spacer(Modifier.height(4.dp))
                Button(
                    onClick = onAction,
                    shape = RoundedCornerShape(12.dp),
                    modifier = Modifier.height(44.dp)
                ) {
                    Text(actionLabel, fontWeight = FontWeight.Bold)
                }
            }
        }
    }
}
