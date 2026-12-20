extends Node2D
## Open demo.tscn and press F6. The gallery repeats for inspection.
## The .tscn you drag into a game scene plays once, then removes itself.

const FOLDERS := ["explosions", "hit-sparks", "magic"]
const GROUPS := ["Explosions", "Hit sparks", "Magic"]
const INK := Color("0c1021")
const GOLD := Color("ffcf74")
const WHITE := Color("f5f4ff")
const MUTED := Color("b9c4e0")
const BLUE := Color("263452")
var pack_dir := ""
var effects: PackedStringArray = []
var index := 0
var current: AnimatedSprite2D
var hits := 0
var name_label := Label.new()
var hint := Label.new()
var example := Button.new()
var combo := false
var combo_file := ""
var beat: Timer
var later: Tween
var tabs: Array[Button] = []
var left := Button.new()
var right := Button.new()
var stage := Node2D.new()
var dummy := Node2D.new()
var gallery := Vector2.ZERO
var area := Vector2.ZERO
var start := 0.0
var end := 0.0
var unit := 1.0
var portrait := false
var active := -1
var blank := false

func _ready() -> void:
	texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	pack_dir = get_script().resource_path.get_base_dir().get_base_dir()
	for folder in FOLDERS:
		var dir := pack_dir.path_join(folder)
		if not DirAccess.dir_exists_absolute(dir):
			continue
		for file in DirAccess.get_files_at(dir):
			file = file.trim_suffix(".remap")
			if not file.ends_with(".tscn"):
				continue
			var path := dir.path_join(file.get_basename())
			if ResourceLoader.exists(path + ".tres") and ResourceLoader.exists(path + ".png"):
				effects.append(folder + "/" + file.get_basename() + ".tres")
	add_child(stage)
	stage.add_child(dummy)
	dummy.draw.connect(_paint_dummy)
	for item in [name_label, hint]:
		item.mouse_filter = Control.MOUSE_FILTER_IGNORE
		item.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		item.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
		add_child(item)
	hint.modulate = MUTED
	_button(example, "Play combo", _toggle)
	example.tooltip_text = "D toggles the hit, burst and return sequence"
	for i in range(3):
		var tab := Button.new()
		_button(tab, GROUPS[i], _jump.bind(i))
		tab.disabled = _first(i) < 0
		tabs.append(tab)
	_button(left, "←", _step.bind(-1))
	_button(right, "→", _step.bind(1))
	left.tooltip_text = "Previous effect"
	right.tooltip_text = "Next effect"
	get_viewport().size_changed.connect(_layout)
	blank = effects.is_empty()
	if blank:
		stage.hide()
		name_label.text = "Restore the pack beside demo/"
		hint.text = "Unzip all folders together and restart."
		for control in tabs + [left,right]:
			control.hide()
		_layout()
		return
	beat = Timer.new()
	_show(0)
	beat.wait_time = 0.68
	beat.timeout.connect(_hit_dummy)
	add_child(beat)
	# The gallery and target start together. D switches to an independent example.

func _toggle() -> void:
	combo = not combo
	_clear_stage()
	if combo:
		current.hide()
		current.queue_free()
		current = null
		for tab in tabs:
			_paint(tab,false)
		active = -1
		beat.start()
		_hit_dummy()
		if not is_instance_valid(current):
			_show(index)
	else:
		_show(index)
	_layout()

func _clear_stage() -> void:
	if beat:
		beat.stop()
	if later and later.is_valid():
		later.kill()
	for child in stage.get_children():
		if child is AnimatedSprite2D:
			child.hide()
			child.queue_free()
	hits = 0
	dummy.show()

func _on_target() -> void:
	PixelFx.spawn(stage, pack_dir.path_join(effects[index]), stage.global_position)

func _button(b: Button, caption: String, action: Callable) -> void:
	b.text = caption
	b.focus_mode = Control.FOCUS_NONE
	b.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	b.pressed.connect(action)
	b.flat = false
	add_child(b)
	_paint(b, false)

func _paint(b: Button, selected: bool) -> void:
	for state in ["normal", "hover", "pressed", "disabled"]:
		var panel := StyleBoxFlat.new()
		panel.set_content_margin_all(0)
		panel.bg_color = GOLD if selected else BLUE
		if state == "pressed" or state == "hover":
			panel.bg_color = panel.bg_color.lightened(0.16)
		if state == "disabled":
			panel.bg_color = INK
		panel.set_corner_radius_all(4)
		b.add_theme_stylebox_override(state, panel)
	for key in ["font_color","font_hover_color","font_pressed_color","font_hover_pressed_color"]:
		b.add_theme_color_override(key, INK if selected else WHITE)

func _first(group: int) -> int:
	for i in range(effects.size()):
		if effects[i].get_base_dir() == FOLDERS[group]:
			return i
	return -1

func _jump(group: int) -> void:
	var start_index := _first(group)
	if start_index >= 0:
		_show(start_index)

func _step(delta: int) -> void:
	_show(index + delta)

func _show(i: int) -> void:
	if effects.is_empty():
		return
	combo = false
	_clear_stage()
	index = wrapi(i, 0, effects.size())
	if is_instance_valid(current):
		current.hide()
		current.queue_free()
	var rel := effects[index]
	current = AnimatedSprite2D.new()
	current.sprite_frames = load(pack_dir.path_join(rel))
	current.animation_finished.connect(_replay.bind(current))
	add_child(current)
	current.play("default")
	_on_target()
	name_label.text = rel.get_file().get_basename() + ".tscn"
	var group := FOLDERS.find(rel.get_base_dir())
	if active != group:
		active = group
		for j in range(tabs.size()):
			_paint(tabs[j], active == j)
	_layout()

func _replay(sprite: AnimatedSprite2D) -> void:
	sprite.hide()
	var pause := sprite.create_tween()
	pause.tween_interval(0.22)
	pause.tween_callback(func():
		if sprite == current:
			sprite.frame = 0
			sprite.show()
			sprite.play("default")
			if not combo:
				_on_target()
	)

func _place(item: Control, x: float, y: float, w: float, h: float, font_size: int) -> void:
	item.add_theme_font_size_override("font_size", font_size)
	item.position = Vector2(x, y).round()
	item.size = Vector2(w, h).floor()

func _layout() -> void:
	area = get_viewport_rect().size
	var w := area.x
	var h := area.y
	var pad := clampf(floor(w * 0.035), 4, 44) if h >= 260 else 4.0
	var font := clampi(int(w / 50), 14, 19)
	var large := mini(clampi(int(w / 27), 14, 28),clampi(int(h / 17),14,28))
	if blank:
		example.hide()
		_place(name_label,0,h/2-32,w,30,large)
		_place(hint,0,h/2,w,30,font)
		queue_redraw()
		return
	var button := clampf(floor(h * 0.084), 44, 60)
	var gap := 4 if w < 520 else 8
	var top_combo := h < 310 or (w < 460 and h < 500)
	var n := 4 if top_combo else 3
	var tab_w := floorf(minf((w - pad*2 - gap*(n-1)) / n, 180))
	var tab_x := floorf((w - n*tab_w - (n-1)*gap) / 2)
	for j in range(3):
		tabs[j].text = ["Blasts","Sparks","Magic"][j] if tab_w < 95 else GROUPS[j]
		_place(tabs[j],tab_x+j*(tab_w+gap),pad,tab_w,button,font)
	start = pad + button + gap
	var tray := maxf(button, floorf(minf(h * 0.15, 104)))
	end = h - tray - pad - gap
	var bottom := end + gap
	var side := minf(button*1.35, maxf(44.0,floorf(w*0.14)))
	var edge := maxf(pad, floorf((w-810)/2))
	_place(left,edge,bottom+floorf((tray-button)/2),side,button,large+4)
	_place(right,w-edge-side,bottom+floorf((tray-button)/2),side,button,large+4)
	var inset := edge+side+3
	var span := w - 2*inset
	var count := "%d / %d" % [index+1,effects.size()]
	hint.text = count + ("    Drag from FileSystem into your scene" if span > 440 else "    FileSystem → scene")
	if combo:
		hint.text = "Combo    •    " + ["Burst", "Hit", "Return"][FOLDERS.find(combo_file.get_base_dir())]
	var title_h := maxf(floorf(tray * 0.55),ceilf(large*1.4))
	_place(name_label,inset,bottom,span,title_h,large)
	_place(hint,inset,bottom+title_h,span,tray-title_h,font if span > 260 else 13)
	portrait = h > w*1.18
	var room := end-start
	var half := minf(room * (0.47 if portrait else 0.88),w * (0.85 if portrait else 0.52))
	gallery = Vector2(w*(0.5 if portrait else 0.29), start+room*(0.27 if portrait else 0.48)).round()
	example.visible = true
	var lift := 0.0 if top_combo else 22.0
	stage.position = Vector2(w*(0.5 if portrait else 0.77),start+room*(0.756 if portrait else 0.49)-lift).round()
	unit = clampf(floorf((room*(0.48 if portrait else 0.92)-2*lift)/64.0), 1.0, 7.0)
	stage.scale = Vector2.ONE * unit
	var pixels := current.sprite_frames.get_frame_texture("default",0).get_width()
	var zoom := clampf(floorf(half / pixels),1.0,12.0)
	current.position = gallery
	current.scale = Vector2.ONE * zoom
	example.text = "Show selection" if combo else "Play combo"
	var lower_w := floorf(minf(192,w*(0.8 if portrait else 0.37)))
	example.modulate = GOLD if combo else Color.WHITE
	if top_combo:
		example.text = "Back" if combo else "Combo"
		_place(example,tab_x+3*(tab_w+gap),pad,tab_w,button,font)
	else:
		_place(example,stage.position.x-lower_w/2,end-50,lower_w,44,font)
	queue_redraw()

func _play_job(group: int, preferred: String, offset := Vector2.ZERO) -> void:
	var path: String = FOLDERS[group] + "/" + preferred + ".tres"
	if not effects.has(path):
		var first := _first(group)
		if first < 0:
			return
		path = effects[first]
	# The running sequence names each file and uses the current selection in its own family.
	if effects[index].get_base_dir() == FOLDERS[group]:
		path = effects[index]
	combo_file = path
	name_label.text = path.get_file().get_basename() + ".tscn"
	if is_instance_valid(current):
		current.hide()
		current.queue_free()
	current = AnimatedSprite2D.new()
	current.sprite_frames = load(pack_dir.path_join(path))
	current.animation_finished.connect(current.hide)
	add_child(current)
	current.play("default")
	_layout()
	# Keep child positions local so an in-flight effect follows the stage on resize.
	PixelFx.spawn(stage, pack_dir.path_join(path), stage.to_global(offset))

func _hit_dummy() -> void:
	if not combo or not dummy.visible or (later and later.is_valid()):
		return
	hits += 1
	if hits % 5 == 0:
		dummy.hide()
		_play_job(0,"explosion-fire-48-a")
		later = create_tween()
		later.tween_interval(1.35)
		later.tween_callback(_play_job.bind(2,"magic-holy-48"))
		later.tween_interval(0.4)
		later.tween_callback(dummy.show)
		later.tween_interval(0.64)
	else:
		_play_job(1,"hit-spark-32-a",Vector2(-5,-2))

func _unhandled_input(event: InputEvent) -> void:
	if blank:
		return
	if event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT:
		_step(1)
	elif event is InputEventKey and event.pressed and not event.echo and event.keycode == KEY_D:
		_toggle()
	elif event.is_action_pressed("ui_accept") or event.is_action_pressed("ui_right"):
		_step(1)
	elif event.is_action_pressed("ui_left"):
		_step(-1)
	elif event is InputEventKey and event.pressed and not event.echo and event.keycode in [KEY_1,KEY_2,KEY_3]:
		_jump(event.keycode-KEY_1)
	else:
		return
	get_viewport().set_input_as_handled()

var touched: Button
var in_preview := false
func _input(event: InputEvent) -> void:
	if blank:
		return
	if event is InputEventMouseButton and event.device == InputEvent.DEVICE_ID_EMULATION:
		get_viewport().set_input_as_handled()
	if not (event is InputEventScreenTouch) or event.index != 0 or event.device == InputEvent.DEVICE_ID_EMULATION:
		return
	get_viewport().set_input_as_handled()
	if event.pressed:
		in_preview = event.position.y >= start and event.position.y < end
		for b in tabs + [left,right,example]:
			if b.visible and b.get_global_rect().has_point(event.position) and not b.disabled:
				touched = b
				touched.modulate = Color("b2bfdc")
				return
	else:
		if touched:
			touched.modulate = GOLD if touched == example and combo else Color.WHITE
			if not event.canceled and touched.get_global_rect().has_point(event.position):
				touched.pressed.emit()
			touched = null
		elif in_preview and not event.canceled and event.position.y >= start and event.position.y < end:
			_step(1)
		in_preview = false

func _paint_dummy() -> void:
	# A small clockwork owl. Each row is one source pixel high.
	var colors := {"#":Color("13142b"),"r":Color("974f47"),"o":Color("df8254"),"y":GOLD,
		"w":WHITE,"b":Color("4f7096"),"s":Color("303c64"),"t":Color("73e2cf")}
	var pixels := [
		"##.............##",
		"#y##.........##y#",
		"#oyy#########yyo#",
		".#rooyyyyyyyoor#.",
		".#obbbbbbbbbbbo#.",
		".#b###bbbbb###b#.",
		"#b#www##b##www#b#",
		"#s#wttw###wttw#s#",
		"#s#tttt#y#tttt#s#",
		".#s####oyo####s#.",
		".##bsssrorsssb##.",
		"#yo##bbbsbbb##oy#",
		"#orbs##yyy##sbro#",
		"#rbbssoywyossbbr#",
		"#ss#bssoyossb#ss#",
		".##.#bssrssb#.##.",
		".....#######.....",
		"....#oyo#oyo#....",
		"....####.####...."]
	for y in range(pixels.size()):
		for x in range(pixels[y].length()):
			var c: String = pixels[y][x]
			if colors.has(c):
				dummy.draw_rect(Rect2(x-8,y-9,1,1),colors[c])

func _draw() -> void:
	draw_rect(Rect2(Vector2.ZERO,area), INK)
	if blank:
		return
	var w := area.x
	var room := end-start
	var sky := Rect2(0,start,w,room)
	draw_rect(sky, Color("11172c"))
	# A quiet patch of sky for checking silhouette and fade.
	var u := unit
	var base := stage.position
	var ground := base.y + 10*u
	var side := 0.0 if portrait else roundf(w*0.55)
	var ridge := roundf(start+room*0.52) if portrait else start
	var width := w-side
	draw_rect(Rect2(side,ridge,width,end-ridge),Color("18203c"))
	for i in range(31):
		var dot := Vector2(side+fmod((i*113+7)*u,width-u*2),ridge+fmod((i*i*13+29)*u,ground-ridge-u))
		draw_rect(Rect2(dot.floor(),Vector2.ONE*u),Color("394874") if i%5 else Color("65749a"))
	# Two receding lines of blocky mountains.
	for layer in range(2):
		var count := ceili(width/(u*3))
		for i in range(count):
			var d := absf(float(i)/count-0.5)
			var depth := sin(i*0.43+layer*2)*1.3+cos(i*0.92)*0.8 + d*11 + 3
			var height := roundf(u*depth*(1.8 if layer==0 else 1.0))
			draw_rect(Rect2(side+i*3*u,ground-height,3*u,height),Color("28365b") if layer==0 else Color("202c4e"))
	draw_rect(Rect2(side,ground,width,end-ground),Color("151c33"))
	draw_rect(Rect2(side,ground,width,2*u),Color("414977"))
	draw_rect(Rect2(side,ground,width,u),Color("6c6795"))
	for i in range(11):
		var x := side + floorf(i*width/11.0)
		draw_rect(Rect2(x,ground+u*2,u*(2+i%5),u),Color("2a3459"))
	draw_rect(Rect2(base.x-12*u,ground,25*u,u),Color("202643"))
	# Registration marks outside the effect's pixels.
	var span := minf(room*(0.21 if portrait else 0.44),w*(0.41 if portrait else 0.24))
	for sx in [-1,1]:
		for sy in [-1,1]:
			var a := gallery + Vector2(sx,sy)*floorf(span)
			draw_rect(Rect2(a,Vector2(-sx*4*u,-sy*u)).abs(),Color("344367"))
			draw_rect(Rect2(a,Vector2(-sx*u,-sy*4*u)).abs(),Color("344367"))
