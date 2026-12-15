package com.solardesign.app

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/** Bảng màu & thành phần giao diện theo mẫu v3 (navy / xanh / AI tím). */
object Ui {
    val Navy = Color(0xFF1B2A56)
    val Blue = Color(0xFF4A8BC2)
    val Bg = Color(0xFFF4F7FB)
    val Line = Color(0xFFDCE5F0)
    val Muted = Color(0xFF66758A)
    val Green = Color(0xFF1F7A3D)
    val Amber = Color(0xFFE0A92E)
    val AmberBg = Color(0xFFFFF7E0)
    val Ai = Color(0xFF6B4FD8)
    val SegBg = Color(0xFFEEF3F9)
}

val SolarColors = lightColorScheme(
    primary = Ui.Navy, onPrimary = Color.White,
    secondary = Ui.Blue, tertiary = Ui.Ai,
    background = Ui.Bg, surface = Color.White, onSurface = Color(0xFF1D2433),
    outline = Ui.Line, error = Color(0xFFC62828),
    primaryContainer = Color(0xFFEAF2F9), onPrimaryContainer = Ui.Navy,
)

@Composable
fun SolarTheme(content: @Composable () -> Unit) = MaterialTheme(colorScheme = SolarColors, content = content)

/** Khung màn hình: tiêu đề + phụ đề + thanh 4 bước, nội dung cuộn, thanh hành động cố định phía dưới. */
@Composable
fun AppScaffold(
    title: String,
    subtitle: String? = null,
    step: Int? = null,
    trailing: @Composable (() -> Unit)? = null,
    bottom: @Composable (RowScope.() -> Unit)? = null,
    scroll: Boolean = true,
    content: @Composable ColumnScope.() -> Unit,
) {
    Column(Modifier.fillMaxSize().background(Ui.Bg).imePadding()) {
        Column(Modifier.fillMaxWidth().background(Color.White).statusBarsPadding().padding(start = 20.dp, end = 12.dp, top = 12.dp, bottom = 12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(title, fontSize = 22.sp, fontWeight = FontWeight.Bold, color = Ui.Navy)
                    if (subtitle != null) Text(subtitle, fontSize = 13.sp, color = Ui.Muted)
                }
                trailing?.invoke()
            }
            if (step != null) {
                Spacer(Modifier.height(10.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.padding(end = 8.dp)) {
                    for (i in 1..4) Box(
                        Modifier.weight(1f).height(4.dp).clip(RoundedCornerShape(2.dp))
                            .background(if (i < step) Ui.Blue else if (i == step) (if (step == 3) Ui.Ai else Ui.Blue) else Ui.Line),
                    )
                }
            }
        }
        HorizontalDivider(color = Ui.Line)
        val body = if (scroll) Modifier.weight(1f).verticalScroll(rememberScrollState()) else Modifier.weight(1f)
        Column(body.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp), content = content)
        if (bottom != null) {
            Column(Modifier.fillMaxWidth().background(Color.White)) {
                HorizontalDivider(color = Ui.Line)
                Row(Modifier.navigationBarsPadding().padding(12.dp), horizontalArrangement = Arrangement.spacedBy(10.dp), content = bottom)
            }
        }
    }
}

/** Thẻ trắng có tiêu đề chữ hoa màu xanh. */
@Composable
fun Section(title: String, accent: Color = Ui.Blue, content: @Composable ColumnScope.() -> Unit) {
    Column(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(Color.White)
            .border(1.dp, Ui.Line, RoundedCornerShape(14.dp)).padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Text(title.uppercase(), fontSize = 12.sp, fontWeight = FontWeight.Bold, color = accent, letterSpacing = 0.8.sp)
        content()
    }
}

/** Ô nhập: nhãn nhỏ phía trên, ô bo góc. */
@Composable
fun Field(label: String, value: String, modifier: Modifier = Modifier.fillMaxWidth(), number: Boolean = false,
          placeholder: String? = null, suffix: String? = null, onChange: (String) -> Unit) =
    Column(modifier, verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(label, fontSize = 12.sp, color = Ui.Muted, maxLines = 1, overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis)
        OutlinedTextField(
            value = value, onValueChange = onChange, singleLine = true, modifier = Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(10.dp),
            placeholder = placeholder?.let { { Text(it, color = Ui.Muted.copy(alpha = .6f)) } },
            suffix = suffix?.let { { Text(it, color = Ui.Muted) } },
            colors = OutlinedTextFieldDefaults.colors(unfocusedBorderColor = Ui.Line, focusedBorderColor = Ui.Blue, unfocusedContainerColor = Color(0xFFFAFCFE)),
            keyboardOptions = KeyboardOptions(keyboardType = if (number) KeyboardType.Decimal else KeyboardType.Text),
        )
    }

@Composable fun Label(t: String) = Text(t, fontSize = 12.sp, color = Ui.Muted)

/** Nút chọn dạng phân đoạn (segmented) như mẫu. */
@Composable
fun <T> Seg(options: List<Pair<T, String>>, selected: T?, modifier: Modifier = Modifier, onSelect: (T) -> Unit) =
    Row(modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).background(Ui.SegBg).padding(3.dp)) {
        options.forEach { (v, text) ->
            val on = v == selected
            Box(
                Modifier.weight(1f).clip(RoundedCornerShape(8.dp)).background(if (on) Color.White else Color.Transparent)
                    .clickable { onSelect(v) }.padding(vertical = 9.dp),
                contentAlignment = Alignment.Center,
            ) { Text(text, fontSize = 13.sp, fontWeight = if (on) FontWeight.Bold else FontWeight.Normal, color = if (on) Ui.Navy else Ui.Muted, maxLines = 1) }
        }
    }

/** Nhiều lựa chọn: dạng chip bo tròn, tự xuống dòng. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun <T> Chips(options: List<Pair<T, String>>, selected: T?, onSelect: (T) -> Unit) =
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        options.forEach { (v, text) ->
            val on = v == selected
            Box(
                Modifier.clip(RoundedCornerShape(16.dp)).background(if (on) Ui.Navy else Color(0xFFEAF2F9))
                    .clickable { onSelect(v) }.padding(horizontal = 12.dp, vertical = 7.dp),
            ) { Text(text, fontSize = 13.sp, color = if (on) Color.White else Ui.Navy, fontWeight = if (on) FontWeight.Bold else FontWeight.Normal) }
        }
    }

@Composable
fun RowScope.PrimaryButton(text: String, onClick: () -> Unit, enabled: Boolean = true, color: Color = Ui.Navy, weight: Float = 1f) =
    Button(onClick = onClick, enabled = enabled, modifier = Modifier.weight(weight).height(50.dp), shape = RoundedCornerShape(12.dp),
        colors = ButtonDefaults.buttonColors(containerColor = color, disabledContainerColor = color.copy(alpha = .4f), disabledContentColor = Color.White)) {
        Text(text, fontWeight = FontWeight.Bold, fontSize = 15.sp)
    }

@Composable
fun RowScope.GhostButton(text: String, onClick: () -> Unit, weight: Float = 1f) =
    OutlinedButton(onClick = onClick, modifier = Modifier.weight(weight).height(50.dp), shape = RoundedCornerShape(12.dp),
        border = BorderStroke(1.dp, Ui.Line), colors = ButtonDefaults.outlinedButtonColors(contentColor = Ui.Navy)) {
        Text(text, fontWeight = FontWeight.Bold, fontSize = 15.sp)
    }

/** Hàng "nhãn ... giá trị" trong thẻ tóm tắt. */
@Composable
fun KeyValue(k: String, v: String) = Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
    Text(k, color = Ui.Muted, fontSize = 14.sp, modifier = Modifier.weight(0.4f))
    Text(v, color = Ui.Navy, fontSize = 14.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(0.6f), textAlign = androidx.compose.ui.text.style.TextAlign.End)
}

fun azName(az: Int): String {
    val n = listOf("Bắc", "Đông Bắc", "Đông", "Đông Nam", "Nam", "Tây Nam", "Tây", "Tây Bắc")
    return n[(((az % 360 + 360) % 360 + 22) / 45) % 8]
}


/** Ô chọn một thiết bị trong danh sách (hoặc "Claude tự chọn"). */
@Composable
fun Picker(label: String, options: List<Triple<String, String, String>>, selected: String?, autoText: String = "Claude tự chọn", onSelect: (String?) -> Unit) {
    var open by androidx.compose.runtime.remember { androidx.compose.runtime.mutableStateOf(false) }
    val cur = options.firstOrNull { it.first == selected }
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(label, fontSize = 12.sp, color = Ui.Muted)
        Box {
            Row(
                Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).background(Color(0xFFFAFCFE)).border(1.dp, if (cur != null) Ui.Blue else Ui.Line, RoundedCornerShape(10.dp))
                    .clickable { open = true }.padding(horizontal = 14.dp, vertical = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(Modifier.weight(1f)) {
                    Text(cur?.second ?: autoText, color = if (cur != null) Ui.Navy else Ui.Ai, fontWeight = FontWeight.Bold, fontSize = 14.sp, maxLines = 1)
                    if (cur != null && cur.third.isNotBlank()) Text(cur.third, fontSize = 12.sp, color = Ui.Muted, maxLines = 1)
                }
                Text("▾", color = Ui.Muted)
            }
            DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
                DropdownMenuItem(text = { Text(autoText, color = Ui.Ai, fontWeight = FontWeight.Bold) }, onClick = { onSelect(null); open = false })
                options.forEach { (id, name, spec) ->
                    DropdownMenuItem(
                        text = { Column { Text(name, fontWeight = FontWeight.Bold, fontSize = 14.sp); if (spec.isNotBlank()) Text(spec, fontSize = 12.sp, color = Ui.Muted) } },
                        onClick = { onSelect(id); open = false },
                    )
                }
            }
        }
    }
}
