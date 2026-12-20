class_name PixelFx
## Plays one Free Pixel Effects animation at a spot and frees it when it ends.
##
##   PixelFx.spawn(level, "res://free-pixel-effects/explosions/explosion-fire-48-a.tres", enemy.global_position)
##
## parent: the node to add it to. Use the level, not an enemy that is about
##         to be freed, or the effect goes with it.
## at:     a global position (enemy.global_position, a hit point).
## size:   1 is the sheet's own size; 2 or 3 for big pixels.


static func spawn(parent: Node, path: String, at: Vector2, size := 1.0) -> AnimatedSprite2D:
	var fx := AnimatedSprite2D.new()
	fx.sprite_frames = load(path)
	fx.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	fx.scale = Vector2(size, size)
	fx.animation_finished.connect(fx.queue_free)
	parent.add_child(fx)
	fx.global_position = at
	fx.play("default")
	return fx
