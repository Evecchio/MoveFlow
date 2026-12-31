package ar.com.monittour.central

import android.content.Context
import android.content.Intent
import androidx.core.content.FileProvider
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.Request
import java.io.File
import java.io.IOException

object AppUpdater {
    suspend fun downloadAndInstall(context: Context, api: MonitApi, apkPath: String) {
        val base = SessionStore(context).serverUrl
        val url = if (apkPath.startsWith("http")) apkPath else "$base$apkPath"
        val outFile = withContext(Dispatchers.IO) {
            val dir = File(context.cacheDir, "updates").apply { mkdirs() }
            val file = File(dir, "monit-tour.apk")
            val req = Request.Builder().url(url).get().build()
            api.httpClient.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) throw IOException("No se pudo descargar la actualización (HTTP ${resp.code})")
                val body = resp.body ?: throw IOException("Respuesta vacía")
                file.outputStream().use { out -> body.byteStream().copyTo(out) }
            }
            file
        }
        val uri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", outFile)
        val installIntent = Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(uri, "application/vnd.android.package-archive")
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        context.startActivity(installIntent)
    }
}
