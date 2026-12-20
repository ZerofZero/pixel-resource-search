FREE PIXEL EFFECTS
30 explosions, hit sparks and magic bursts for 2D games

Place one in Godot 4
  Copy the pack folder into your project. Let Godot finish importing.
  Open demo/demo.tscn and press F6. Pick a group, then use the arrows.
  Find the .tscn shown under the effect in Godot's FileSystem dock.
  Drag it into your 2D scene at the spot you want. Run that scene.
  The effect plays once, centered there, then removes its own node.

  The demo enlarges the pixels. In your game, scale 1 is the original
  size. You only need the matching .tscn, .tres and .png together.
  If you already use a script called PixelFx, skip demo/ and fx.gd.
  Use preview.png to choose an effect instead. For a mid-game trigger,
  see Godot 4 below.

What's in here
  explosions/   12 effects, 32 to 64 px, 8 or 12 frames, 12 fps
  hit-sparks/   10 effects, 16 to 48 px, 6 or 8 frames, 15 fps
  magic/         8 effects, 32 to 64 px, 12 frames, 12 fps
  rpg-maker/     the same 30, ready for RPG Maker MV and MZ
  demo/          the Godot 4 preview for all 30
  fx.gd          PixelFx.spawn(): play one in Godot 4 with one line

All 30 are one-shots: they play once, so don't set them to loop.
The hit sparks end on an empty frame. The explosions and magic fade
to a few wisps on the last frame, so hide or free the sprite when
the animation finishes.

Every effect is a PNG sprite sheet (one row, transparent background)
with a JSON file and a Godot SpriteFrames file (.tres) of the same name
next to it. The JSON has the frame size, frame count, fps, columns
and rows, each frame's x/y, and the palette. File names say the size:
hit-spark-24.png is 24 x 24 per frame.

Colors
  Six palettes: fire, gold, toxic, frost, arcane and white. The exact
  hex values are in each JSON file under "palette".

Which file is which
  preview.png shows every effect, a few frames each.
  The color is in the file name, except the plain hit sparks
  (hit-spark-16, -24, -32-a, -32-b, -48), which are gold.
  Names ending -a and -b are two different takes on the same effect
  at the same size. Use either, or both for variety.

  explosions/
    explosion-fire-32-a   fire           32 px   8 frames
    explosion-fire-32-b   fire           32 px   8 frames
    explosion-fire-48-a   fire           48 px  12 frames
    explosion-fire-48-b   fire           48 px  12 frames
    explosion-fire-64-a   fire           64 px  12 frames
    explosion-fire-64-b   fire           64 px  12 frames
    explosion-frost-32    frost          32 px   8 frames
    explosion-frost-48    frost          48 px  12 frames
    explosion-frost-64    frost          64 px  12 frames
    explosion-gold-48     gold           48 px  12 frames
    explosion-toxic-48    toxic          48 px  12 frames
    explosion-toxic-64    toxic          64 px  12 frames
  hit-sparks/
    hit-spark-16          gold           16 px   6 frames
    hit-spark-24          gold           24 px   8 frames
    hit-spark-32-a        gold           32 px   8 frames
    hit-spark-32-b        gold           32 px   8 frames
    hit-spark-48          gold           48 px   8 frames
    hit-spark-arcane-32   arcane         32 px   8 frames
    hit-spark-fire-24     fire           24 px   8 frames
    hit-spark-fire-48     fire           48 px   8 frames
    hit-spark-frost-32    frost          32 px   8 frames
    hit-spark-white-32    white          32 px   8 frames
  magic/
    magic-arcane-32       arcane         32 px  12 frames
    magic-arcane-48       arcane         48 px  12 frames
    magic-arcane-64       arcane         64 px  12 frames
    magic-fire-48         fire           48 px  12 frames
    magic-holy-32         holy (gold)    32 px  12 frames
    magic-holy-48         holy (gold)    48 px  12 frames
    magic-ice-48          ice (frost)    48 px  12 frames
    magic-poison-48       poison (toxic) 48 px  12 frames

Godot 4
  Every effect has a SpriteFrames file (.tres) next to its PNG, with one
  animation called "default". Copy the folder into your project (you
  can leave out rpg-maker/), add an AnimatedSprite2D, drag the .tres
  onto its Sprite Frames, then call play() or turn on Autoplay. It plays
  once at the right speed. To remove it when it's done, connect its
  animation_finished signal to queue_free. Tested in Godot 4.3 to 4.7.
  For crisp pixels everywhere: Project Settings > Rendering > Textures >
  Canvas Textures > Default Texture Filter: Nearest. (Or set Texture
  Filter to Nearest on each sprite.)
  To play one from code, at a position, and clean it up after:
  (The paths below assume the folder sits at res://free-pixel-effects/.)

    func spawn_effect(path: String, at: Vector2) -> void:
        var fx := AnimatedSprite2D.new()
        fx.sprite_frames = load(path)
        fx.animation_finished.connect(fx.queue_free)
        add_child(fx)
        fx.global_position = at
        fx.play()

    # when an enemy dies:
    spawn_effect("res://free-pixel-effects/explosions/explosion-fire-48-a.tres", enemy.global_position)
    # when a sword hit lands, at the point of contact:
    spawn_effect("res://free-pixel-effects/hit-sparks/hit-spark-24.tres", hit_point)
  Or use fx.gd, which does the same from any script in one line
  (it adds a class called PixelFx):

    PixelFx.spawn(level, "res://free-pixel-effects/explosions/explosion-fire-48-a.tres", enemy.global_position)

  level is the node to add it to: the level, not the enemy you are
  about to free, or the effect goes with it. An optional fourth
  argument, size, scales it (2 or 3 for big pixels).
  The owl shows the same effect at a fixed scale. Play combo (D) uses
  PixelFx.spawn() to hit the owl, make it disappear and bring it back.
  Your selection replaces the hit, burst or return for its group.
  Both views and the filename follow the combo. Press D to go back.
  To recreate the sequence in your game, call PixelFx.spawn() for
  each event with the matching .tres. The defaults are hit-spark-32-a,
  explosion-fire-48-a and magic-holy-48.
  Press 1, 2 or 3 to jump between groups. Space, Enter or a click
  in the preview advances one effect. Left goes back.
  If a preview is missing, restore the matching files from the ZIP
  and let Godot import them before running the demo again.

  Without the .tres: on a Sprite2D, set Animation > Hframes to the
  "columns" value in the JSON (Vframes is 1) and animate the frame
  property with an AnimationPlayer.

Unity
  Import the PNG, Texture Type: Sprite, Sprite Mode: Multiple,
  Filter Mode: Point, Compression: None. Sprite Editor > Slice >
  Grid By Cell Size, using frame_width and frame_height from the JSON.

GameMaker
  Create Sprite > Import Strip Image, number of frames = frame_count.
  Set the sprite's speed to the fps from the JSON (Frames Per Second).
  Set the sprite's Origin to Middle Centre so it plays on the spot.
  Untick Interpolate colours between pixels in Game Options > Graphics
  or they'll look blurry. GameMaker loops sprites, so give the effect
  its own object with an Animation End event that calls
  instance_destroy(), then spawn it where it happens:
    instance_create_layer(x, y, "Instances", obj_explosion);

Defold
  Make a Tile Source from the PNG with Tile Width and Tile Height set
  to the frame size, add an animation with Start Tile 1, End Tile =
  frame_count, Playback: Once Forward, and the fps from the JSON.

RPG Maker MV and MZ
  The rpg-maker folder has all 30 as ready animations: a sheet for
  img/animations (192 px cells, scaled up 3 times with hard pixels)
  and a database entry for each. Save and close your project, open
  rpg-maker/add-to-project.html in Chrome or Edge, and choose your
  project folder. It backs up your Animations.json, adds the 30 after
  your last animation and lists their numbers. Then set a skill's or
  item's Animation to one of them. In Firefox or Safari the same page
  walks you through copying the sheets and swapping in a new
  Animations.json. MZ needs version 1.4.0 or later; MV works as is.

License
  CC0 1.0. Use them in anything, commercial included. No credit needed.
  This includes the Godot scenes, SpriteFrames and scripts in this ZIP.
  See LICENSE.txt.

Rate it
  A rating on the itch page helps other developers find this pack:
  https://cs5475.itch.io/free-pixel-effects
  If an effect you need is missing, say so in the comments there.

More effects in this style
  The paid Pixel Battle Effects collection has its own license.
  It includes 54 battle effects
  (spells, heals, portals, slashes, buffs and debuffs, projectiles and
  explosions), each in several colors at 32, 48 and 64 px, with 648
  RPG Maker MV/MZ animations and ready Godot scenes:
  https://cs5475.itch.io/pixel-battle-effects-complete
  Try all 54 in your browser first, free:
  https://cs5475.itch.io/pixel-battle-effects-viewer

Made with Puff
  I used Puff for all of these. It's a pixel effect generator that
  runs in the browser. The web version is free and exports GIFs; the
  $5 version exports sheets like these in your own palette (paste any
  Lospec palette), from 16 to 128 px, with your own frame count.
  https://cs5475.itch.io/puff
  Six more explosion styles I made with it (shockwave, smoke, debris
  and others) are in Pixel Explosions:
  https://cs5475.itch.io/pixel-explosions
