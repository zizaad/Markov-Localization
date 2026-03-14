import numpy as np
import random
import pygame
from collections import deque


# Константы для отрисовки
HEX_SIZE = 30  # радиус описанной окружности (расстояние от центра до вершины)
HEX_WIDTH = HEX_SIZE * np.sqrt(3)  # ширина шестиугольника (по горизонтали)
HEX_HEIGHT = HEX_SIZE * 2  

# ============== ГЕКСАГОНАЛЬНАЯ КАРТА ==============
class HexMap:
    # Направления: 0=восток, 1=северо-восток, 2=северо-запад, 
    #              3=запад, 4=юго-запад, 5=юго-восток
    directions = [[(0,1), (0,1)], [(-1,0), (-1, 1)], [(-1,-1), (-1,0)], [(0,-1), (0,-1)], [(1,-1), (1, 0)], [(1,0), (1, 1)]]
    
    def __init__(self, width, height, wall_ratio=0.2):
        self.width = width
        self.height = height
        self.hexs = {}  # (r, q) -> {'type': 'floor'/'wall', 'color': 'red'/'green'}
        
        # Создаём все клетки проходимыми
        for q in range(width):
            for r in range(height):
                color = random.choice(['red', 'green'])
                self.hexs[(r, q)] = {'type': 'floor', 'color': color}
        
        # Добавляем стены
        n_walls = int(width * height * wall_ratio)
        all_positions = list(self.hexs.keys())
        random.shuffle(all_positions)
        for i in range(n_walls):
            r, q = all_positions[i]
            self.hexs[(r, q)]['type'] = 'wall'
            self.hexs[(r, q)]['color'] = None
        
        self._ensure_connectivity()
    
    def _ensure_connectivity(self):
        """BFS для связности"""
        floor_hexs = [(r, q) for (r, q), hex in self.hexs.items() if hex['type'] == 'floor']
        if not floor_hexs:
            return
        
        start = floor_hexs[len(floor_hexs)//2]
        visited = {start}
        queue = deque([start])
        
        while queue:
            r, q = queue.popleft()
            for direction in range(len(self.directions)):
                nr, nq = self.neighbor(r, q, direction)  # ИСПРАВЛЕНО
                if (nr, nq) in self.hexs and self.hexs[(nr, nq)]['type'] == 'floor' and (nr, nq) not in visited:
                    visited.add((nr, nq))
                    queue.append((nr, nq))
        
        # Недостижимые клетки становятся стенами
        for r, q in floor_hexs:
            if (r, q) not in visited:
                self.hexs[(r, q)]['type'] = 'wall'
                self.hexs[(r, q)]['color'] = None
    
    def is_wall(self, r, q):
        return (r, q) not in self.hexs or self.hexs[(r, q)]['type'] == 'wall'
    
    def get_true_color(self, r, q):
        if self.is_wall(r, q):
            return None
        return self.hexs[(r, q)]['color']
    
    def neighbor(self, r, q, direction):
        """Возвращает (новая r, новая q) для соседа в направлении direction"""
        if r % 2 == 0:
            dr, dq = self.directions[direction][0]
        else:
            dr, dq = self.directions[direction][1]
        return r + dr, q + dq
    
    def get_all_floor_hexs(self):
        return [(r, q) for (r, q), hex in self.hexs.items() if hex['type'] == 'floor']


# ============== МОДЕЛЬ ДВИЖЕНИЯ ==============
class MotionModel:
    def __init__(self, move_exact=0.8, move_under=0.1, move_over=0.1,
                 turn_exact=0.9, turn_error=0.05):
        self.move_probs = [move_under, move_exact, move_over]  # 0, 1, 2 клетки
        self.turn_exact = turn_exact
        self.turn_error = turn_error
    
    def get_move_distribution(self, r, q, theta, game_map):
        """Вероятности попасть в разные клетки после движения"""
        result = {}
        
        # Проверяем, сколько можно проехать
        can_move = [0]  # всегда можно остаться
        
        # Можем ли проехать 1 клетку?
        nr1, nq1 = game_map.neighbor(r, q, theta)  # ИСПРАВЛЕНО: получаем (r, q)
        if not game_map.is_wall(nr1, nq1):
            can_move.append(1)
            
            # Можем ли проехать 2 клетки?
            nr2, nq2 = game_map.neighbor(nr1, nq1, theta)  # ИСПРАВЛЕНО
            if not game_map.is_wall(nr2, nq2):
                can_move.append(2)
        
        # Распределяем вероятности
        for steps in [0, 1, 2]:
            prob = self.move_probs[steps]
            if prob == 0:
                continue
            
            if steps in can_move:
                # Достижимо - едем
                cr, cq = r, q
                for _ in range(steps):
                    cr, cq = game_map.neighbor(cr, cq, theta)
                result[(cr, cq)] = result.get((cr, cq), 0) + prob
            else:
                # Недостижимо - едем максимально далеко
                max_steps = max(can_move)
                cr, cq = r, q
                for _ in range(max_steps):
                    cr, cq = game_map.neighbor(cr, cq, theta)
                result[(cr, cq)] = result.get((cr, cq), 0) + prob
        
        return result
    
    def get_turn_distribution(self, current_theta, target_dir):
        """Вероятности поворота"""
        result = {}
        exact = (current_theta + target_dir) % 6
        result[exact] = self.turn_exact
        result[(exact + 1) % 6] = self.turn_error
        result[(exact - 1) % 6] = self.turn_error
        return result
    
    def sample_move(self, r, q, theta, game_map):
        """Реальное движение для симуляции"""
        # Определяем, сколько можно проехать
        nr1, nq1 = game_map.neighbor(r, q, theta)
        can_move_1 = not game_map.is_wall(nr1, nq1)
        can_move_2 = can_move_1 and not game_map.is_wall(*game_map.neighbor(nr1, nq1, theta))
        
        rand = random.random()
        if rand < self.move_probs[0]:
            steps = 0
        elif rand < self.move_probs[0] + self.move_probs[1]:
            steps = 1
        else:
            steps = 2
        
        # Ограничиваем стенами
        if steps == 1 and not can_move_1:
            steps = 0
        elif steps == 2:
            if not can_move_2:
                steps = 1 if can_move_1 else 0
        
        # Двигаемся
        cr, cq = r, q
        for _ in range(steps):
            cr, cq = game_map.neighbor(cr, cq, theta)
        return cr, cq
    
    def sample_turn(self, current_theta, target_dir):
        """Реальный поворот для симуляции"""
        rand = random.random()
        if rand < self.turn_exact:
            return (current_theta + target_dir) % 6
        elif rand < self.turn_exact + self.turn_error:
            return (current_theta + target_dir + 1) % 6
        else:
            return (current_theta + target_dir - 1) % 6


# ============== МОДЕЛЬ СЕНСОРА ==============
class SensorModel:
    def __init__(self, p_correct_color=0.9, p_correct_wall=0.95):
        self.p_correct_color = p_correct_color
        self.p_error_color = 1 - p_correct_color
        
        self.p_correct_wall = p_correct_wall
        self.p_false_wall = 1 - p_correct_wall
    
    def get_color_likelihood(self, measurement, r, q, game_map):
        """P(цвет | клетка) - как раньше"""
        true_color = game_map.get_true_color(r, q)
        if true_color is None:
            return 0
        return self.p_correct_color if measurement == true_color else self.p_error_color
    
    def sample_color_measurement(self, r, q, game_map):
        """Реальное измерение для симуляции"""
        true_color = game_map.get_true_color(r, q)
        if random.random() < self.p_correct_color:
            return true_color
        # Противоположный цвет (для двух цветов)
        return 'red' if true_color == 'green' else 'green'
    
    def get_wall_likelihood(self, wall_detected, r, q, theta, game_map):
        """
        wall_detected: True/False - видит ли робот стену впереди
        Возвращает P(измерение | состояние)
        """
        # Проверяем, есть ли стена впереди на самом деле
        nr, nq = game_map.neighbor(r, q, theta)
        wall_ahead = game_map.is_wall(nr, nq)
        
        if wall_detected:
            # Робот говорит "стена"
            return self.p_correct_wall if wall_ahead else self.p_false_wall
        else:
            # Робот говорит "свободно"
            return (1 - self.p_correct_wall) if wall_ahead else (1 - self.p_false_wall)
    
    def sample_wall_measurement(self, r, q, theta, game_map):
        """Реальное измерение стены для симуляции"""
        nr, nq = game_map.neighbor(r, q, theta)
        wall_ahead = game_map.is_wall(nr, nq)
        
        prob = random.random()
        if wall_ahead:
            if prob <= self.p_correct_wall:
                return True
            return False
        else:
            if prob >= self.p_false_wall:
                return False
            return True


# ============== УБЕЖДЕНИЕ (BELIEF) ==============
class Belief:
    def __init__(self, game_map):
        self.game_map = game_map
        self.width = game_map.width
        self.height = game_map.height
        self.full_belief = {}  # (r, q, theta) -> prob
        self.hex_belief = {}  # (r, q) -> prob
        self._init_uniform()
    
    def _init_uniform(self):
        """Равномерное распределение"""
        floor_hexs = self.game_map.get_all_floor_hexs()
        n_hexs = len(floor_hexs)
        prob_per_hex = 1.0 / n_hexs
        prob_per_state = prob_per_hex / 6
        
        for r, q in floor_hexs:
            self.hex_belief[(r, q)] = prob_per_hex
            for theta in range(6):
                self.full_belief[(r, q, theta)] = prob_per_state
    
    def normalize(self):
        """Нормировка"""
        total = sum(self.full_belief.values())
        if total == 0:
            self._init_uniform()
            return
        
        for key in self.full_belief:
            self.full_belief[key] /= total
        
        # Обновляем hex_belief
        self.hex_belief = {}
        for (r, q, theta), prob in self.full_belief.items():
            self.hex_belief[(r, q)] = self.hex_belief.get((r, q), 0) + prob
    
    def update_by_turn(self, target_dir, motion_model):
        """Bel' = Σ P(θ'|θ) * Bel"""
        new_belief = {}
        for (r, q, theta), prob in self.full_belief.items():
            transitions = motion_model.get_turn_distribution(theta, target_dir)
            for new_theta, trans_prob in transitions.items():
                key = (r, q, new_theta)
                new_belief[key] = new_belief.get(key, 0) + prob * trans_prob
        self.full_belief = new_belief
        self.normalize()
    
    def update_by_move(self, motion_model):
        """Bel' = Σ P(q',r'|q,r,θ) * Bel"""
        new_belief = {}
        for (r, q, theta), prob in self.full_belief.items():
            transitions = motion_model.get_move_distribution(r, q, theta, self.game_map)
            for (nr, nq), trans_prob in transitions.items():
                key = (nr, nq, theta)
                new_belief[key] = new_belief.get(key, 0) + prob * trans_prob
        self.full_belief = new_belief
        self.normalize()

    def update_by_sense(self, color_measurement, wall_measurement, sensor_model):
        """Обновление по двум измерениям: цвет и стена"""
        for (r, q, theta), prob in list(self.full_belief.items()):
            if prob == 0:
                continue
            
            # Правдоподобие по цвету
            color_like = sensor_model.get_color_likelihood(
                color_measurement, r, q, self.game_map
            )
            
            # Правдоподобие по стене
            wall_like = sensor_model.get_wall_likelihood(
                wall_measurement, r, q, theta, self.game_map
            )
            
            # Общее правдоподобие (произведение, если независимы)
            likelihood = color_like * wall_like
            
            self.full_belief[(r, q, theta)] = prob * likelihood
        
        self.normalize()
    
    def get_most_probable_hex(self):
        return max(self.hex_belief.items(), key=lambda x: x[1])[0] if self.hex_belief else None
    
    def get_confidence(self):
        hex = self.get_most_probable_hex()
        return self.hex_belief.get(hex, 0) if hex else 0
    
    def get_matrix(self):
        """Матрица вероятностей для визуализации"""
        matrix = [[0.0 for _ in range(self.width)] for _ in range(self.height)]
        for (r, q), prob in self.hex_belief.items():
            matrix[r][q] = prob
        return matrix


# ============== РОБОТ ==============
class Robot:
    def __init__(self, game_map, motion_model, sensor_model, belief):
        self.game_map = game_map
        self.motion = motion_model
        self.sensor = sensor_model
        self.belief = belief
        
        # Случайное начальное положение
        floor_hexs = game_map.get_all_floor_hexs()
        self.true_r, self.true_q = random.choice(floor_hexs)
        self.true_theta = random.randint(0, 5)
    
    def turn(self, target_dir):
        self.true_theta = self.motion.sample_turn(self.true_theta, target_dir)
        self.belief.update_by_turn(target_dir, self.motion)
        return self.true_theta
    
    def move_forward(self):
        self.true_r, self.true_q = self.motion.sample_move(
            self.true_r, self.true_q, self.true_theta, self.game_map
        )
        self.belief.update_by_move(self.motion)
        return self.true_r, self.true_q
    
    def sense(self):
        """Измеряет и цвет, и стену впереди"""
        # Измерение цвета
        color = self.sensor.sample_color_measurement(self.true_r, self.true_q, self.game_map)
        
        # Измерение стены
        wall = self.sensor.sample_wall_measurement(
            self.true_r, self.true_q, self.true_theta, self.game_map
        )
        
        # Обновляем убеждение
        self.belief.update_by_sense(color, wall, self.sensor)
        
        return color, wall
    
    def teleport_random(self):
        floor_hexs = self.game_map.get_all_floor_hexs()
        self.true_r, self.true_q = random.choice(floor_hexs)
        self.true_theta = random.randint(0, 5)
        self.belief._init_uniform()
    
    def get_status(self):
        return (self.belief.get_most_probable_hex(), self.belief.get_confidence())

# координаты в гексагон
def hex_to_pixel(r, q):
    """Преобразование координат (r, q) в экранные координаты центра шестиугольника (pointy-top)."""
    x = HEX_SIZE * np.sqrt(3) * (q + 0.5 * (r % 2))
    y = HEX_SIZE * 1.5 * r
    return x, y

def draw_hex(surface, color, center, alpha=255):
    """Рисует один шестиугольник (pointy-top) с центром в center."""
    x, y = center
    points = []
    for i in range(6):
        angle_deg = 60 * i - 30  # поворот для pointy-top
        angle_rad = np.pi / 180 * angle_deg
        px = x + HEX_SIZE * np.cos(angle_rad)
        py = y + HEX_SIZE * np.sin(angle_rad)
        points.append((px, py))
    # Если нужна прозрачность, можно создать поверхность с per-pixel alpha
    if alpha < 255:
        s = pygame.Surface((HEX_SIZE*2, HEX_SIZE*2), pygame.SRCALPHA)
        s.set_alpha(alpha)
    pygame.draw.polygon(surface, color, points)
    pygame.draw.polygon(surface, (0,0,0), points, 1)  # обводка

def draw_robot(surface, pos, theta, game_map, r, q, off_x, off_y):
    x, y = pos
    # Тело робота
    pygame.draw.circle(surface, (0, 0, 255), (int(x), int(y)), int(HEX_SIZE * 0.4))
    
    # Центр передней клетки со смещением
    fr, fq = game_map.neighbor(r, q, theta)
    if (fr, fq) in game_map.hexs:
        f_center = hex_to_pixel(fr, fq)
        fx = off_x + f_center[0]
        fy = off_y + f_center[1]
        
        # Вектор направления
        dx = fx - x
        dy = fy - y
        dist = np.hypot(dx, dy)
        if dist > 0:
            # Нормируем и ограничиваем длину стрелки
            ndx = dx / dist
            ndy = dy / dist
            arrow_len = HEX_SIZE * 0.8  # можно подобрать нужную длину
            end_x = x + ndx * arrow_len
            end_y = y + ndy * arrow_len
            
            # Рисуем линию-стрелку
            pygame.draw.line(surface, (255, 255, 255), (x, y), (end_x, end_y), 3)
            
            # Опционально: треугольная головка
            angle = np.arctan2(dy, dx)
            left_x = end_x - 5 * np.cos(angle - np.pi/6)
            left_y = end_y - 5 * np.sin(angle - np.pi/6)
            right_x = end_x - 5 * np.cos(angle + np.pi/6)
            right_y = end_y - 5 * np.sin(angle + np.pi/6)
            pygame.draw.polygon(surface, (255, 255, 255), 
                                [(end_x, end_y), (left_x, left_y), (right_x, right_y)])


# ============== ВИЗУАЛИЗАЦИЯ (простая консольная) ==============
def print_map(game_map):
    """Красивый вывод карты"""
    print("\n" + "=" * (game_map.width * 3 + 10))
    print("КАРТА".center(game_map.width * 3 + 10))
    print("=" * (game_map.width * 3 + 10))
    
    for r in range(game_map.height):
        if r % 2 == 1:
            print("    ", end="")
        else:
            print("  ", end="")
        
        print(f"r{r:2}: ", end="")
        for q in range(game_map.width):
            if game_map.is_wall(r, q):
                print("🧱", end=" ")
            else:
                color = game_map.get_true_color(r, q)
                if color == 'red':
                    print("🔴", end=" ")
                else:
                    print("🟢", end=" ")
        print()
    print()

def print_belief(belief, game_map):
    """Вывод вероятностей"""
    matrix = belief.get_matrix()
    print("\n" + "=" * (game_map.width * 6 + 7))
    print("ВЕРОЯТНОСТИ".center(game_map.width * 6 + 7))
    print("=" * (game_map.width * 6 + 7))
    
    for r in range(game_map.height):
        if r % 2 == 0:
            print(f"r={r:2d} |", end="")
        else:
            print(f"   r={r:2d} |", end="")
        
        for q in range(game_map.width):
            if game_map.is_wall(r, q):
                print(" ███ ", end="|")
            else:
                prob = matrix[r][q]
                print(f"{prob:5.3f}", end="|")
        print()
    print()

# ============== ВИЗУАЛИЗАЦИЯ (pygame) ==============
# отрисовка карты в pygame
def draw_map(surface, game_map, offset, robot=None, belief=None, show_belief=False,
             highlight_front_color=None, confidence_threshold=None):
    """Отрисовывает карту с заданным смещением.
    Если show_belief=True, то отображает вероятности (желтые кружки) и обводит наиболее вероятную клетку.
    """
    font = pygame.font.SysFont('Arial', 14) 
    off_x, off_y = offset
    # Сначала рисуем все клетки
    for (r, q), cell in game_map.hexs.items():
        center = hex_to_pixel(r, q)
        x = off_x + center[0]
        y = off_y + center[1]
        if cell['type'] == 'wall':
            color = (80, 80, 80)
        else:
            if cell['color'] == 'red':
                color = (255, 100, 100)
            else:
                color = (100, 255, 100)
        draw_hex(surface, color, (x, y))
    
    if show_belief and belief is not None:
        # Определяем максимальную вероятность для масштабирования
        max_prob = max(belief.hex_belief.values()) if belief.hex_belief else 1
        for (r, q), prob in belief.hex_belief.items():
            if prob > 0 and not game_map.is_wall(r, q):
                center = hex_to_pixel(r, q)
                x = off_x + center[0]
                y = off_y + center[1]
                # Радиус кружка пропорционален вероятности
                radius = int(HEX_SIZE * 0.6 * (prob / max_prob))
                if radius > 0:
                    # Жёлтый полупрозрачный круг
                    s = pygame.Surface((radius*2, radius*2), pygame.SRCALPHA)
                    pygame.draw.circle(s, (255, 255, 0, 180), (radius, radius), radius)
                    surface.blit(s, (int(x - radius), int(y - radius)))
        for (r, q), prob in belief.hex_belief.items():
            if prob > 0 and not game_map.is_wall(r, q):
                center = hex_to_pixel(r, q)
                x = off_x + center[0]
                y = off_y + center[1]
                # Форматируем вероятность до 2 знаков
                text = f"{prob:.2f}"
                text_surface = font.render(text, True, (0, 0, 0))  # черный цвет
                # Центрируем текст
                text_rect = text_surface.get_rect(center=(x, y))
                surface.blit(text_surface, text_rect)
        
        # Обводим наиболее вероятную клетку
        most_prob = belief.get_most_probable_hex()
        if most_prob:
            confidence = belief.get_confidence()
            if confidence_threshold is not None and confidence >= confidence_threshold:
                border_color = (0, 0, 0)  
            else:
                border_color = (0, 255, 255)  # голубой
            r, q = most_prob
            center = hex_to_pixel(r, q)
            x = off_x + center[0]
            y = off_y + center[1]
            # Рисуем толстую окружность (можно через polygon с большой обводкой)
            points = []
            for i in range(6):
                angle_deg = 60 * i - 30
                angle_rad = np.pi / 180 * angle_deg
                px = x + (HEX_SIZE+3) * np.cos(angle_rad)
                py = y + (HEX_SIZE+3) * np.sin(angle_rad)
                points.append((px, py))
            pygame.draw.polygon(surface, (0, 255, 255), points, 3)
    
    if robot:
        # Рисуем реального робота
        r, q, theta = robot.true_r, robot.true_q, robot.true_theta
        center = hex_to_pixel(r, q)
        x = off_x + center[0]
        y = off_y + center[1]
        # В правой части он полупрозрачный
        if show_belief:
            # Полупрозрачный серенький
            s = pygame.Surface((HEX_SIZE, HEX_SIZE), pygame.SRCALPHA)
            pygame.draw.circle(s, (0, 0, 255, 100), (HEX_SIZE//2, HEX_SIZE//2), int(HEX_SIZE*0.4))
            surface.blit(s, (int(x - HEX_SIZE//2), int(y - HEX_SIZE//2)))
            # Стрелка тоже полупрозрачная
            # (упрощённо, можно пропустить)
        else:
            # В левой части - яркий робот
            draw_robot(surface, (x, y), theta, game_map, r, q, off_x, off_y)

    # Подсветка клетки перед роботом
    if highlight_front_color is not None and robot is not None:
        fr, fq = game_map.neighbor(robot.true_r, robot.true_q, robot.true_theta)
        if (fr, fq) in game_map.hexs:  # проверяем, что клетка существует
            center = hex_to_pixel(fr, fq)
            x = off_x + center[0]
            y = off_y + center[1]
            points = []
            for i in range(6):
                angle_deg = 60 * i - 30
                angle_rad = np.pi / 180 * angle_deg
                px = x + HEX_SIZE * np.cos(angle_rad)
                py = y + HEX_SIZE * np.sin(angle_rad)
                points.append((px, py))
            pygame.draw.polygon(surface, highlight_front_color, points, 3)

def visualization_loop(game_map, motion, sensor, belief, robot, confidence_threshold):
    pygame.init()
    # Рассчитываем размер окна под карту и вероятности (две колонки)
    # Оценим максимальные экранные координаты
    max_x = 0
    max_y = 0
    for r, q in game_map.hexs:
        x, y = hex_to_pixel(r, q)
        max_x = max(max_x, x)
        max_y = max(max_y, y)
    map_width = int(max_x + HEX_SIZE*2)
    map_height = int(max_y + HEX_SIZE*2)
    
    # Окно будет шириной в 2 карты + отступ
    win_width = map_width * 2 + 50
    win_height = map_height + 50
    screen = pygame.display.set_mode((win_width, win_height))
    pygame.display.set_caption("Hex Localization")
    clock = pygame.time.Clock()

    # Шрифт для текста уверенности
    font = pygame.font.SysFont('Arial', 20) 
    # Определим области отрисовки
    map_rect = pygame.Rect(20, 20, map_width, map_height)
    belief_rect = pygame.Rect(map_width + 30, 20, map_width, map_height)
    
    running = True
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key == pygame.K_UP:
                    robot.move_forward()
                elif event.key == pygame.K_LEFT:
                    robot.turn(5)  # поворот против часовой (направление 5 = -1 mod 6)
                elif event.key == pygame.K_RIGHT:
                    robot.turn(1)  # поворот по часовой
                elif event.key == pygame.K_DOWN:
                    color, wall = robot.sense()
                    print(f"Измерение: цвет {color}, стена {wall}")

                elif event.key == pygame.K_t:
                    robot.teleport_random()
                    print("Телепорт")
        
        # Отрисовка
        screen.fill((30, 30, 30))
        
        # Левая часть: карта с реальным роботом
        draw_map(
            screen, game_map, map_rect.topleft, robot=robot, show_belief=False,
            confidence_threshold=confidence_threshold, highlight_front_color=(255, 0, 255)
            )
        
        # Правая часть: убеждение
        draw_map(
            screen, game_map, belief_rect.topleft, robot=robot, belief=belief, show_belief=True,
            confidence_threshold=confidence_threshold, 
            )

        # Отображаем текущую уверенность и статус локализации
        confidence = belief.get_confidence()
        if confidence_threshold is not None and confidence >= confidence_threshold:
            status_text = f"Confidence: {confidence:.3f} LOCALIZED!"
            color = (0, 255, 0)
        else:
            status_text = f"Confidence: {confidence:.3f}"
            color = (255, 255, 255)
        text_surface = font.render(status_text, True, color)
        screen.blit(text_surface, (10, win_height-40))

        pygame.display.flip()
        clock.tick(30)
    
    pygame.quit()

# ============== ГЛАВНАЯ ФУНКЦИЯ ==============
def main():
    # Параметры
    width, height = 10, 8
    wall_ratio = 0.15
    confidence_threshold = 0.9
    
    print("=" * 60)
    print("МАРКОВСКАЯ ЛОКАЛИЗАЦИЯ НА ГЕКСАГОНАХ")
    print("=" * 60)
    
    # Создаём карту
    game_map = HexMap(width, height, wall_ratio)
    print_map(game_map)
    
    # Модели
    motion = MotionModel()
    sensor = SensorModel(p_correct_color=0.9, p_correct_wall=0.95)
    belief = Belief(game_map)
    robot = Robot(game_map, motion, sensor, belief)
    
    visualization_loop(game_map, motion, sensor, belief, robot, confidence_threshold)


if __name__ == "__main__":
    main()