"""Flappy Earphone — A Flappy Bird-style Pygame with wired earphone controls.

Controls:
  Wired Earphone:
    - Volume Up     : Flap Up
    - Volume Down   : Dive Down
    - Middle Button : Pause / Resume (also Start / Restart)

  Keyboard (fallback & toggles):
    - Space / Up / W : Flap Up
    - Down / S       : Dive Down
    - P / Esc        : Pause / Resume
    - R / Enter      : Restart (on Game Over)
    - F1             : Toggle OS Volume Lock (consume volume keys while focused)
    - M              : Mute / Unmute sound effects
"""

from __future__ import annotations

import json
import math
import random
from dataclasses import dataclass
from pathlib import Path

import pygame

from media_keys import ACTION_DOWN, ACTION_PAUSE, ACTION_UP, MediaKeyListener
from sounds import SoundBank

# Window & world dimensions
WIDTH = 480
HEIGHT = 720
GROUND_HEIGHT = 96
PLAYABLE_HEIGHT = HEIGHT - GROUND_HEIGHT
FPS = 60

# Physics
GRAVITY = 980.0
FLAP_UP_VELOCITY = -350.0
DIVE_DOWN_VELOCITY = 370.0
MAX_FALL_SPEED = 560.0

# Pipe settings
PIPE_WIDTH = 74
PIPE_CAP_HEIGHT = 28
PIPE_CAP_OVERHANG = 6
BASE_PIPE_SPEED = 185.0
BASE_PIPE_GAP = 168
MIN_PIPE_GAP = 128
PIPE_SPAWN_DISTANCE = 255.0

# Bird settings
BIRD_X = 128
BIRD_RADIUS = 17

# Colors
SKY_TOP = (92, 192, 245)
SKY_BOTTOM = (196, 238, 255)
CLOUD_COLOR = (248, 252, 255)
CITY_COLOR = (158, 214, 235)
GROUND_TOP = (108, 204, 72)
GROUND_STRIPE = (88, 178, 56)
DIRT_COLOR = (222, 200, 140)
DIRT_DARK = (202, 178, 118)

PIPE_BODY = (88, 198, 66)
PIPE_HIGHLIGHT = (138, 230, 108)
PIPE_SHADOW = (56, 146, 42)
PIPE_OUTLINE = (34, 88, 26)

BIRD_BODY = (255, 210, 48)
BIRD_BELLY = (255, 236, 140)
BIRD_WING = (255, 168, 34)
BIRD_BEAK = (244, 98, 42)
BIRD_OUTLINE = (52, 38, 22)

WHITE = (255, 255, 255)
DARK_TEXT = (30, 38, 52)
PANEL_BG = (250, 246, 228)
PANEL_BORDER = (84, 68, 44)
ACCENT_GREEN = (64, 190, 96)
ACCENT_BLUE = (58, 152, 242)
ACCENT_ORANGE = (242, 138, 48)

HIGHSCORE_PATH = Path(__file__).with_name("highscore.json")


@dataclass
class PipePair:
    x: float
    gap_y: float
    gap_size: float
    passed: bool = False


@dataclass
class Particle:
    x: float
    y: float
    vx: float
    vy: float
    radius: float
    life: float
    max_life: float
    color: tuple[int, int, int]


@dataclass
class Cloud:
    x: float
    y: float
    scale: float
    speed: float


def load_highscore() -> int:
    try:
        data = json.loads(HIGHSCORE_PATH.read_text(encoding="utf-8"))
        return int(data.get("highscore", 0))
    except Exception:
        return 0


def save_highscore(score: int) -> None:
    try:
        HIGHSCORE_PATH.write_text(json.dumps({"highscore": score}), encoding="utf-8")
    except Exception:
        pass


def make_sky_surface() -> pygame.Surface:
    surf = pygame.Surface((WIDTH, PLAYABLE_HEIGHT))
    for y in range(PLAYABLE_HEIGHT):
        t = y / max(1, PLAYABLE_HEIGHT - 1)
        r = int(SKY_TOP[0] + (SKY_BOTTOM[0] - SKY_TOP[0]) * t)
        g = int(SKY_TOP[1] + (SKY_BOTTOM[1] - SKY_TOP[1]) * t)
        b = int(SKY_TOP[2] + (SKY_BOTTOM[2] - SKY_TOP[2]) * t)
        pygame.draw.line(surf, (r, g, b), (0, y), (WIDTH, y))
    return surf


def draw_cloud(surface: pygame.Surface, cloud: Cloud) -> None:
    cx, cy, s = int(cloud.x), int(cloud.y), cloud.scale
    pygame.draw.circle(surface, CLOUD_COLOR, (cx, cy), int(22 * s))
    pygame.draw.circle(surface, CLOUD_COLOR, (cx - int(20 * s), cy + int(6 * s)), int(16 * s))
    pygame.draw.circle(surface, CLOUD_COLOR, (cx + int(22 * s), cy + int(5 * s)), int(18 * s))
    pygame.draw.rect(
        surface,
        CLOUD_COLOR,
        (cx - int(22 * s), cy + int(4 * s), int(44 * s), int(18 * s)),
        border_radius=int(8 * s),
    )


def draw_pipe(surface: pygame.Surface, pipe: PipePair) -> None:
    x = int(pipe.x)
    top_h = int(pipe.gap_y - pipe.gap_size / 2)
    bot_y = int(pipe.gap_y + pipe.gap_size / 2)
    bot_h = PLAYABLE_HEIGHT - bot_y

    def _draw_segment(rx: int, ry: int, rw: int, rh: int, cap_at_bottom: bool) -> None:
        if rh <= 0:
            return
        body_rect = pygame.Rect(rx, ry, rw, rh)
        pygame.draw.rect(surface, PIPE_BODY, body_rect)
        pygame.draw.rect(surface, PIPE_HIGHLIGHT, (rx + 6, ry, 12, rh))
        pygame.draw.rect(surface, PIPE_SHADOW, (rx + rw - 14, ry, 14, rh))
        pygame.draw.rect(surface, PIPE_OUTLINE, body_rect, 2)

        cap_y = ry + rh - PIPE_CAP_HEIGHT if cap_at_bottom else ry
        cap_rect = pygame.Rect(
            rx - PIPE_CAP_OVERHANG,
            cap_y,
            rw + PIPE_CAP_OVERHANG * 2,
            PIPE_CAP_HEIGHT,
        )
        pygame.draw.rect(surface, PIPE_BODY, cap_rect, border_radius=4)
        pygame.draw.rect(
            surface,
            PIPE_HIGHLIGHT,
            (cap_rect.x + 7, cap_rect.y + 3, 14, PIPE_CAP_HEIGHT - 6),
        )
        pygame.draw.rect(
            surface,
            PIPE_SHADOW,
            (cap_rect.right - 16, cap_rect.y + 3, 13, PIPE_CAP_HEIGHT - 6),
        )
        pygame.draw.rect(surface, PIPE_OUTLINE, cap_rect, 2, border_radius=4)

    _draw_segment(x, 0, PIPE_WIDTH, top_h, cap_at_bottom=True)
    _draw_segment(x, bot_y, PIPE_WIDTH, bot_h, cap_at_bottom=False)


def draw_bird(surface: pygame.Surface, x: float, y: float, vy: float, anim_t: float) -> None:
    # Tilt bird based on vertical speed
    angle = max(-65.0, min(28.0, -vy * 0.085))
    bird_surf = pygame.Surface((60, 52), pygame.SRCALPHA)
    cx, cy = 28, 26

    # Body
    pygame.draw.ellipse(bird_surf, BIRD_BODY, (cx - 18, cy - 14, 36, 28))
    pygame.draw.ellipse(bird_surf, BIRD_BELLY, (cx - 12, cy - 2, 22, 14))
    pygame.draw.ellipse(bird_surf, BIRD_OUTLINE, (cx - 18, cy - 14, 36, 28), 2)

    # Wing (animated flap)
    wing_offset = int(math.sin(anim_t * 16.0) * 4)
    wing_rect = (cx - 13, cy - 4 + wing_offset, 18, 12)
    pygame.draw.ellipse(bird_surf, BIRD_WING, wing_rect)
    pygame.draw.ellipse(bird_surf, BIRD_OUTLINE, wing_rect, 2)

    # Eye
    pygame.draw.circle(bird_surf, WHITE, (cx + 8, cy - 5), 6)
    pygame.draw.circle(bird_surf, BIRD_OUTLINE, (cx + 8, cy - 5), 6, 2)
    pygame.draw.circle(bird_surf, DARK_TEXT, (cx + 10, cy - 5), 2)

    # Beak
    beak_pts = [(cx + 15, cy - 2), (cx + 26, cy + 2), (cx + 15, cy + 6)]
    pygame.draw.polygon(bird_surf, BIRD_BEAK, beak_pts)
    pygame.draw.polygon(bird_surf, BIRD_OUTLINE, beak_pts, 2)

    # Cute miniature wired-earphone detail on the bird!
    pygame.draw.arc(bird_surf, (45, 55, 72), (cx - 10, cy - 19, 18, 16), 0.3, 2.7, 3)
    pygame.draw.circle(bird_surf, (58, 152, 242), (cx - 1, cy - 2), 4)
    pygame.draw.circle(bird_surf, DARK_TEXT, (cx - 1, cy - 2), 4, 1)

    rotated = pygame.transform.rotozoom(bird_surf, angle, 1.0)
    rect = rotated.get_rect(center=(int(x), int(y)))
    surface.blit(rotated, rect)


def circle_rect_collide(cx: float, cy: float, r: float, rect: pygame.Rect) -> bool:
    closest_x = max(rect.left, min(cx, rect.right))
    closest_y = max(rect.top, min(cy, rect.bottom))
    dx = cx - closest_x
    dy = cy - closest_y
    return dx * dx + dy * dy < r * r


def draw_text_shadow(
    surface: pygame.Surface,
    font: pygame.font.Font,
    text: str,
    color: tuple[int, int, int],
    center: tuple[int, int],
    shadow_offset: int = 2,
) -> None:
    shadow = font.render(text, True, (24, 30, 42))
    fg = font.render(text, True, color)
    s_rect = shadow.get_rect(center=(center[0] + shadow_offset, center[1] + shadow_offset))
    f_rect = fg.get_rect(center=center)
    surface.blit(shadow, s_rect)
    surface.blit(fg, f_rect)


class FlappyEarphoneGame:
    def __init__(self) -> None:
        pygame.init()
        pygame.display.set_caption("Flappy Earphone — Vol+ Up | Vol- Down | Middle Pause")
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        self.clock = pygame.time.Clock()

        # Fonts
        self.font_title = pygame.font.SysFont("segoeui", 40, bold=True)
        self.font_score = pygame.font.SysFont("segoeui", 48, bold=True)
        self.font_large = pygame.font.SysFont("segoeui", 28, bold=True)
        self.font_med = pygame.font.SysFont("segoeui", 19, bold=True)
        self.font_small = pygame.font.SysFont("segoeui", 15)

        self.sky_surface = make_sky_surface()
        self.sounds = SoundBank()
        self.media_keys = MediaKeyListener(intercept_when_focused=True)

        # Attach Pygame HWND so we only intercept volume keys when game is focused
        wm_info = pygame.display.get_wm_info()
        hwnd = wm_info.get("window")
        if hwnd:
            self.media_keys.set_game_hwnd(int(hwnd))
        self.hook_active = self.media_keys.start()

        # Background elements
        self.clouds = [
            Cloud(80, 110, 1.0, 16),
            Cloud(260, 180, 0.8, 12),
            Cloud(420, 85, 1.15, 20),
        ]
        self.ground_scroll = 0.0
        self.city_scroll = 0.0

        # Game state
        self.state = "title"  # "title" | "playing" | "paused" | "gameover"
        self.highscore = load_highscore()
        self.bird_y = PLAYABLE_HEIGHT * 0.46
        self.bird_vy = 0.0
        self.anim_t = 0.0
        self.score = 0
        self.pipes: list[PipePair] = []
        self.particles: list[Particle] = []
        self.gameover_cooldown = 0.0

        # Visual feedback badge for last button pressed
        self.last_input_label = ""
        self.last_input_color = ACCENT_BLUE
        self.last_input_timer = 0.0

    def reset_round(self) -> None:
        self.bird_y = PLAYABLE_HEIGHT * 0.46
        self.bird_vy = 0.0
        self.score = 0
        self.pipes.clear()
        self.particles.clear()
        self.spawn_pipe(WIDTH + 120)
        self.gameover_cooldown = 0.0

    def spawn_pipe(self, x: float) -> None:
        gap_size = max(MIN_PIPE_GAP, BASE_PIPE_GAP - self.score * 0.9)
        margin = 82 + gap_size / 2
        gap_y = random.uniform(margin, PLAYABLE_HEIGHT - margin)
        self.pipes.append(PipePair(x=x, gap_y=gap_y, gap_size=gap_size))

    def spawn_particles(
        self,
        x: float,
        y: float,
        count: int,
        color: tuple[int, int, int],
        vy_bias: float = 0.0,
        speed_scale: float = 1.0,
    ) -> None:
        for _ in range(count):
            ang = random.uniform(0, math.pi * 2)
            spd = random.uniform(40, 140) * speed_scale
            self.particles.append(
                Particle(
                    x=x,
                    y=y,
                    vx=math.cos(ang) * spd - 40,
                    vy=math.sin(ang) * spd + vy_bias,
                    radius=random.uniform(3.0, 5.5),
                    life=0.35,
                    max_life=0.35,
                    color=color,
                )
            )

    def flash_input(self, label: str, color: tuple[int, int, int]) -> None:
        self.last_input_label = label
        self.last_input_color = color
        self.last_input_timer = 0.75

    def handle_action(self, action: str, source: str) -> None:
        if action == ACTION_UP:
            self.flash_input(f"{source}: UP", ACCENT_GREEN)
            if self.state == "title":
                self.reset_round()
                self.state = "playing"
                self.bird_vy = FLAP_UP_VELOCITY
                self.sounds.play(self.sounds.flap_up)
                self.spawn_particles(BIRD_X - 10, self.bird_y + 6, 6, WHITE, vy_bias=60)
            elif self.state == "playing":
                self.bird_vy = FLAP_UP_VELOCITY
                self.sounds.play(self.sounds.flap_up)
                self.spawn_particles(BIRD_X - 10, self.bird_y + 6, 6, WHITE, vy_bias=60)
            elif self.state == "gameover" and self.gameover_cooldown <= 0.0:
                self.reset_round()
                self.state = "playing"
                self.bird_vy = FLAP_UP_VELOCITY
                self.sounds.play(self.sounds.flap_up)

        elif action == ACTION_DOWN:
            self.flash_input(f"{source}: DOWN", ACCENT_ORANGE)
            if self.state == "title":
                self.reset_round()
                self.state = "playing"
                self.bird_vy = DIVE_DOWN_VELOCITY * 0.65
                self.sounds.play(self.sounds.dive_down)
                self.spawn_particles(BIRD_X - 6, self.bird_y - 8, 6, (255, 232, 130), vy_bias=-60)
            elif self.state == "playing":
                self.bird_vy = max(self.bird_vy + 200.0, DIVE_DOWN_VELOCITY)
                self.sounds.play(self.sounds.dive_down)
                self.spawn_particles(BIRD_X - 6, self.bird_y - 8, 6, (255, 232, 130), vy_bias=-60)

        elif action == ACTION_PAUSE:
            self.flash_input(f"{source}: PAUSE", ACCENT_BLUE)
            if self.state == "playing":
                self.state = "paused"
                self.sounds.play(self.sounds.pause)
            elif self.state == "paused":
                self.state = "playing"
                self.sounds.play(self.sounds.pause)
            elif self.state == "title":
                self.reset_round()
                self.state = "playing"
                self.bird_vy = FLAP_UP_VELOCITY * 0.8
                self.sounds.play(self.sounds.flap_up)
            elif self.state == "gameover" and self.gameover_cooldown <= 0.0:
                self.reset_round()
                self.state = "playing"
                self.sounds.play(self.sounds.flap_up)

    def trigger_gameover(self) -> None:
        self.state = "gameover"
        self.gameover_cooldown = 0.55
        self.sounds.play(self.sounds.hit)
        self.spawn_particles(BIRD_X, self.bird_y, 16, BIRD_BODY, speed_scale=1.5)
        if self.score > self.highscore:
            self.highscore = self.score
            save_highscore(self.highscore)

    def process_events(self) -> bool:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_SPACE, pygame.K_UP, pygame.K_w):
                    self.handle_action(ACTION_UP, "Key")
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    self.handle_action(ACTION_DOWN, "Key")
                elif event.key in (pygame.K_p, pygame.K_ESCAPE):
                    self.handle_action(ACTION_PAUSE, "Key")
                elif event.key in (pygame.K_r, pygame.K_RETURN):
                    if self.state == "gameover" and self.gameover_cooldown <= 0.0:
                        self.reset_round()
                        self.state = "playing"
                elif event.key == pygame.K_F1:
                    self.media_keys.intercept_when_focused = not self.media_keys.intercept_when_focused
                elif event.key == pygame.K_m:
                    self.sounds.muted = not self.sounds.muted

        # Poll wired-earphone / media key events
        for m_event in self.media_keys.poll():
            self.handle_action(m_event.action, m_event.source)

        return True

    def update(self, dt: float) -> None:
        self.anim_t += dt
        if self.last_input_timer > 0.0:
            self.last_input_timer = max(0.0, self.last_input_timer - dt)
        if self.gameover_cooldown > 0.0:
            self.gameover_cooldown = max(0.0, self.gameover_cooldown - dt)

        # Update particles even on gameover
        for p in self.particles[:]:
            p.x += p.vx * dt
            p.y += p.vy * dt
            p.life -= dt
            if p.life <= 0:
                self.particles.remove(p)

        if self.state in ("paused", "gameover"):
            return

        # Scroll clouds
        for c in self.clouds:
            c.x -= c.speed * dt
            if c.x < -60:
                c.x = WIDTH + 60
                c.y = random.uniform(60, 220)

        pipe_speed = BASE_PIPE_SPEED + min(85.0, self.score * 2.5)
        self.ground_scroll = (self.ground_scroll + pipe_speed * dt) % 48
        self.city_scroll = (self.city_scroll + 28.0 * dt) % 120

        if self.state == "title":
            self.bird_y = PLAYABLE_HEIGHT * 0.46 + math.sin(self.anim_t * 3.5) * 10.0
            self.bird_vy = 0.0
            return

        # Playing state physics
        self.bird_vy = min(MAX_FALL_SPEED, self.bird_vy + GRAVITY * dt)
        self.bird_y += self.bird_vy * dt

        # Ceiling clamp
        if self.bird_y < BIRD_RADIUS + 4:
            self.bird_y = BIRD_RADIUS + 4
            self.bird_vy = max(0.0, self.bird_vy)

        # Ground collision
        if self.bird_y + BIRD_RADIUS >= PLAYABLE_HEIGHT:
            self.bird_y = PLAYABLE_HEIGHT - BIRD_RADIUS
            self.trigger_gameover()
            return

        # Move & spawn pipes
        for pipe in self.pipes:
            pipe.x -= pipe_speed * dt
            if not pipe.passed and pipe.x + PIPE_WIDTH < BIRD_X:
                pipe.passed = True
                self.score += 1
                self.sounds.play(self.sounds.score)

        while self.pipes and self.pipes[0].x + PIPE_WIDTH + PIPE_CAP_OVERHANG < -20:
            self.pipes.pop(0)

        if not self.pipes or (WIDTH - self.pipes[-1].x) >= PIPE_SPAWN_DISTANCE:
            self.spawn_pipe(WIDTH + 40)

        # Pipe collision
        for pipe in self.pipes:
            top_h = int(pipe.gap_y - pipe.gap_size / 2)
            bot_y = int(pipe.gap_y + pipe.gap_size / 2)
            top_rect = pygame.Rect(int(pipe.x), 0, PIPE_WIDTH, top_h)
            bot_rect = pygame.Rect(int(pipe.x), bot_y, PIPE_WIDTH, PLAYABLE_HEIGHT - bot_y)
            if circle_rect_collide(BIRD_X, self.bird_y, BIRD_RADIUS - 2, top_rect) or circle_rect_collide(
                BIRD_X, self.bird_y, BIRD_RADIUS - 2, bot_rect
            ):
                self.trigger_gameover()
                return

    def draw_background(self) -> None:
        self.screen.blit(self.sky_surface, (0, 0))
        for c in self.clouds:
            draw_cloud(self.screen, c)

        # Distant skyline silhouettes
        base_y = PLAYABLE_HEIGHT
        buildings = [42, 74, 56, 92, 48, 66]
        start_x = -int(self.city_scroll)
        i = 0
        x = start_x
        while x < WIDTH + 60:
            bh = buildings[i % len(buildings)]
            pygame.draw.rect(self.screen, CITY_COLOR, (x, base_y - bh, 38, bh))
            x += 40
            i += 1

    def draw_ground(self) -> None:
        y = PLAYABLE_HEIGHT
        pygame.draw.rect(self.screen, DIRT_COLOR, (0, y, WIDTH, GROUND_HEIGHT))
        pygame.draw.rect(self.screen, GROUND_TOP, (0, y, WIDTH, 20))
        pygame.draw.line(self.screen, PIPE_OUTLINE, (0, y), (WIDTH, y), 3)

        # Scrolling diagonal grass stripes
        offset = int(self.ground_scroll)
        for sx in range(-48, WIDTH + 48, 24):
            pts = [
                (sx - offset, y + 3),
                (sx - offset + 12, y + 3),
                (sx - offset + 4, y + 18),
                (sx - offset - 8, y + 18),
            ]
            pygame.draw.polygon(self.screen, GROUND_STRIPE, pts)

        # Subtle dirt pebbles
        for px in range(-48, WIDTH + 48, 48):
            pygame.draw.circle(self.screen, DIRT_DARK, (px - offset + 16, y + 46), 4)
            pygame.draw.circle(self.screen, DIRT_DARK, (px - offset + 34, y + 68), 3)

    def draw_hud(self) -> None:
        # Score at top center during play/pause
        if self.state in ("playing", "paused"):
            draw_text_shadow(self.screen, self.font_score, str(self.score), WHITE, (WIDTH // 2, 54))

        # Status bar in ground area
        lock_txt = "ON" if self.media_keys.intercept_when_focused else "OFF"
        mute_txt = "MUTED" if self.sounds.muted else "SFX ON"
        hook_txt = "Earphone Hook Ready" if self.hook_active else "Keyboard Mode"
        status = f"{hook_txt}  |  Vol Lock (F1): {lock_txt}  |  {mute_txt} (M)"
        txt_surf = self.font_small.render(status, True, DARK_TEXT)
        self.screen.blit(txt_surf, txt_surf.get_rect(center=(WIDTH // 2, HEIGHT - 22)))

        # Controls hint line in ground area
        hint = "Vol+: Up   |   Vol-: Down   |   Middle Btn: Pause/Resume"
        hint_surf = self.font_small.render(hint, True, (75, 62, 42))
        self.screen.blit(hint_surf, hint_surf.get_rect(center=(WIDTH // 2, HEIGHT - 48)))

        # Live input flash badge
        if self.last_input_timer > 0.0 and self.last_input_label:
            badge_surf = self.font_small.render(self.last_input_label, True, WHITE)
            pad_w = badge_surf.get_width() + 18
            badge_rect = pygame.Rect(14, 14, pad_w, 28)
            pygame.draw.rect(self.screen, self.last_input_color, badge_rect, border_radius=14)
            pygame.draw.rect(self.screen, DARK_TEXT, badge_rect, 2, border_radius=14)
            self.screen.blit(badge_surf, badge_surf.get_rect(center=badge_rect.center))

    def draw_overlay_card(self, rect: pygame.Rect) -> None:
        shadow = rect.move(4, 5)
        pygame.draw.rect(self.screen, (40, 48, 60, 120), shadow, border_radius=16)
        pygame.draw.rect(self.screen, PANEL_BG, rect, border_radius=16)
        pygame.draw.rect(self.screen, PANEL_BORDER, rect, 3, border_radius=16)

    def draw_overlays(self) -> None:
        if self.state == "title":
            draw_text_shadow(self.screen, self.font_title, "FLAPPY EARPHONE", WHITE, (WIDTH // 2, 126))
            card = pygame.Rect(46, 360, WIDTH - 92, 198)
            self.draw_overlay_card(card)

            lines = [
                ("Earphone & Keyboard Controls", self.font_med, DARK_TEXT, 392),
                ("Vol +  /  Space / Up   ->  Flap Up", self.font_small, (38, 128, 64), 432),
                ("Vol -  /  Down         ->  Dive Down", self.font_small, (196, 98, 22), 460),
                ("Middle Btn  /  P       ->  Pause / Resume", self.font_small, (36, 108, 188), 488),
                ("Press Vol+, Vol-, Middle Btn, or Space to Start!", self.font_small, DARK_TEXT, 530),
            ]
            for text, font, color, cy in lines:
                s = font.render(text, True, color)
                self.screen.blit(s, s.get_rect(center=(WIDTH // 2, cy)))

        elif self.state == "paused":
            dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            dim.fill((16, 24, 36, 115))
            self.screen.blit(dim, (0, 0))

            card = pygame.Rect(74, 245, WIDTH - 148, 175)
            self.draw_overlay_card(card)
            draw_text_shadow(self.screen, self.font_large, "PAUSED", ACCENT_BLUE, (WIDTH // 2, 294), 1)
            msg1 = self.font_med.render("Press Middle Button or P", True, DARK_TEXT)
            msg2 = self.font_small.render("to resume flight", True, (90, 96, 110))
            self.screen.blit(msg1, msg1.get_rect(center=(WIDTH // 2, 345)))
            self.screen.blit(msg2, msg2.get_rect(center=(WIDTH // 2, 376)))

        elif self.state == "gameover":
            dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            dim.fill((20, 18, 28, 110))
            self.screen.blit(dim, (0, 0))

            draw_text_shadow(self.screen, self.font_title, "GAME OVER", (255, 104, 84), (WIDTH // 2, 180))
            card = pygame.Rect(68, 232, WIDTH - 136, 210)
            self.draw_overlay_card(card)

            s_lbl = self.font_med.render(f"Score:  {self.score}", True, DARK_TEXT)
            b_lbl = self.font_med.render(f"Best:   {self.highscore}", True, (186, 118, 22))
            r_lbl = self.font_small.render("Press Middle Btn, Vol +, or Enter to Retry", True, (42, 116, 192))
            self.screen.blit(s_lbl, s_lbl.get_rect(center=(WIDTH // 2, 286)))
            self.screen.blit(b_lbl, b_lbl.get_rect(center=(WIDTH // 2, 330)))
            self.screen.blit(r_lbl, r_lbl.get_rect(center=(WIDTH // 2, 394)))

    def draw(self) -> None:
        self.draw_background()
        for pipe in self.pipes:
            draw_pipe(self.screen, pipe)
        for p in self.particles:
            alpha_ratio = max(0.0, p.life / p.max_life)
            r = max(1, int(p.radius * alpha_ratio))
            pygame.draw.circle(self.screen, p.color, (int(p.x), int(p.y)), r)
        draw_bird(self.screen, BIRD_X, self.bird_y, self.bird_vy, self.anim_t)
        self.draw_ground()
        self.draw_hud()
        self.draw_overlays()
        pygame.display.flip()

    def run(self) -> None:
        try:
            running = True
            while running:
                dt = min(self.clock.tick(FPS) / 1000.0, 0.05)
                running = self.process_events()
                self.update(dt)
                self.draw()
        finally:
            self.media_keys.stop()
            pygame.quit()


if __name__ == "__main__":
    FlappyEarphoneGame().run()
