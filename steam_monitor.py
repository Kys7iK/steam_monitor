
"""
Steam Download Monitor
Скрипт для отслеживания скорости загрузки игр в Steam
Работает независимо от места установки лаунчера
"""

import os
import re
import time
import json
import glob
import platform
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any


class SteamMonitor:
    """Класс для мониторинга загрузок Steam"""
    
    def __init__(self):
        self.steam_path = None
        self.download_logs_path = None
        self.content_logs_path = None
        self.last_download_info = {}
        
    def find_steam_path(self) -> Optional[str]:
        """
        Автоматически находит путь к Steam независимо от места установки
        Использует реестр Windows и стандартные пути
        """
        system = platform.system()
        
        if system == "Windows":
            # Пробуем найти через реестр Windows
            try:
                import winreg
                # Проверяем 64-битный реестр
                try:
                    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, 
                                       r"SOFTWARE\WOW6432Node\Valve\Steam") as key:
                        steam_path = winreg.QueryValueEx(key, "InstallPath")[0]
                        if os.path.exists(steam_path):
                            return steam_path
                except:
                    pass
                
                # Проверяем 32-битный реестр
                try:
                    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, 
                                       r"SOFTWARE\Valve\Steam") as key:
                        steam_path = winreg.QueryValueEx(key, "InstallPath")[0]
                        if os.path.exists(steam_path):
                            return steam_path
                except:
                    pass
                    
                # Проверяем текущего пользователя
                try:
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 
                                       r"SOFTWARE\Valve\Steam") as key:
                        steam_path = winreg.QueryValueEx(key, "SteamPath")[0]
                        if os.path.exists(steam_path):
                            return steam_path
                except:
                    pass
            except ImportError:
                pass
            
            # Стандартные пути установки Windows
            possible_paths = [
                os.path.expandvars(r"%ProgramFiles(x86)%\Steam"),
                os.path.expandvars(r"%ProgramFiles%\Steam"),
                r"C:\Program Files (x86)\Steam",
                r"C:\Program Files\Steam",
                os.path.expandvars(r"%LOCALAPPDATA%\Steam"),
            ]
            
        elif system == "Darwin":  # macOS
            possible_paths = [
                os.path.expanduser("~/Library/Application Support/Steam"),
                "/Applications/Steam.app/Contents/MacOS",
            ]
            
        else:  # Linux
            possible_paths = [
                os.path.expanduser("~/.local/share/Steam"),
                os.path.expanduser("~/.steam"),
                os.path.expanduser("~/.steam/steam"),
                "/usr/games/steam",
            ]
        
        # Ищем Steam в возможных путях
        for path in possible_paths:
            if os.path.exists(path):
                # Проверяем наличие steam.exe (Windows) или steam (Linux/Mac)
                if system == "Windows":
                    if os.path.exists(os.path.join(path, "steam.exe")):
                        return path
                else:
                    if os.path.exists(os.path.join(path, "steam")) or \
                       os.path.exists(os.path.join(path, "steam.sh")):
                        return path
        
        return None
    
    def get_logs_directory(self) -> Optional[str]:
        """Получает путь к директории с логами Steam"""
        if not self.steam_path:
            return None
            
        system = platform.system()
        
        if system == "Windows":
            logs_path = os.path.join(self.steam_path, "logs")
        elif system == "Darwin":
            logs_path = os.path.join(self.steam_path, "logs")
        else:  # Linux
            logs_path = os.path.join(self.steam_path, "logs")
        
        if os.path.exists(logs_path):
            return logs_path
        return None
    
    def parse_content_log(self) -> Dict[str, Any]:
        """
        Парсит content_log.txt для получения информации о загрузках
        """
        download_info = {
            'active': False,
            'game_name': None,
            'game_id': None,
            'download_speed': 0,
            'downloaded_bytes': 0,
            'total_bytes': 0,
            'status': 'idle'
        }
        
        if not self.content_logs_path:
            return download_info
        
        content_log = os.path.join(self.content_logs_path, "content_log.txt")
        
        if not os.path.exists(content_log):
            return download_info
        
        try:
            # Читаем последние 500 строк лога
            with open(content_log, 'r', encoding='utf-8', errors='ignore') as f:
                lines = f.readlines()
                last_lines = lines[-500:] if len(lines) > 500 else lines
            
            # Ищем информацию о текущей загрузке
            for line in reversed(last_lines):
                line = line.strip()
                
                # Проверяем активную загрузку
                if 'AppID' in line and 'download' in line.lower():
                    # Извлекаем AppID
                    appid_match = re.search(r'AppID\s*(\d+)', line)
                    if appid_match:
                        download_info['game_id'] = appid_match.group(1)
                
                # Ищем название игры
                if 'Downloading update' in line or 'Downloading chunk' in line:
                    download_info['active'] = True
                    download_info['status'] = 'downloading'
                
                # Проверяем статус паузы
                if 'paused' in line.lower() or 'suspended' in line.lower():
                    download_info['status'] = 'paused'
                
                # Проверяем завершение загрузки
                if 'download complete' in line.lower() or 'fully installed' in line.lower():
                    download_info['status'] = 'completed'
                    download_info['active'] = False
            
            # Получаем название игры из AppID
            if download_info['game_id']:
                download_info['game_name'] = self.get_game_name(download_info['game_id'])
                
        except Exception as e:
            print(f"Ошибка чтения content_log: {e}")
        
        return download_info
    
    def parse_download_stats(self) -> Dict[str, Any]:
        """
        Получает статистику загрузки из различных источников Steam
        """
        stats = {
            'download_speed': 0,
            'peak_speed': 0,
            'downloaded_bytes': 0,
        }
        
        if not self.content_logs_path:
            return stats
        
        # Пробуем найти информацию в логах
        logs_to_check = [
            "content_log.txt",
            "download_log.txt",
            "cloud_log.txt"
        ]
        
        for log_name in logs_to_check:
            log_path = os.path.join(self.content_logs_path, log_name)
            if os.path.exists(log_path):
                try:
                    with open(log_path, 'r', encoding='utf-8', errors='ignore') as f:
                        lines = f.readlines()
                        last_lines = lines[-200:] if len(lines) > 200 else lines
                    
                    for line in reversed(last_lines):
                        # Ищем скорость загрузки в разных форматах
                        speed_patterns = [
                            r'(\d+\.?\d*)\s*MB/s',
                            r'(\d+\.?\d*)\s*Mbps',
                            r'(\d+\.?\d*)\s*KB/s',
                            r'downloading at\s*(\d+\.?\d*)',
                            r'rate:\s*(\d+\.?\d*)',
                        ]
                        
                        for pattern in speed_patterns:
                            match = re.search(pattern, line, re.IGNORECASE)
                            if match:
                                speed = float(match.group(1))
                                if 'KB/s' in line or 'KB' in line:
                                    speed = speed / 1024  # Конвертируем в MB/s
                                stats['download_speed'] = speed
                                break
                        
                        if stats['download_speed'] > 0:
                            break
                            
                except Exception as e:
                    continue
        
        return stats
    
    def get_game_name(self, appid: str) -> str:
        """
        Получает название игры по AppID из кэша Steam
        """
        # Пробуем найти в appcache
        appinfo_path = None
        if self.steam_path:
            possible_paths = [
                os.path.join(self.steam_path, "appcache", "appinfo.vdf"),
                os.path.join(self.steam_path, "steamapps", "appmanifest_{}.acf".format(appid)),
            ]
            
            for path in possible_paths:
                if os.path.exists(path):
                    appinfo_path = path
                    break
        
        # Если нашли appmanifest файл
        if appinfo_path and appinfo_path.endswith('.acf'):
            try:
                with open(appinfo_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
                    name_match = re.search(r'"name"\s*"([^"]+)"', content)
                    if name_match:
                        return name_match.group(1)
            except:
                pass
        
        # Пробуем найти в steamapps
        if self.steam_path:
            steamapps_paths = [
                os.path.join(self.steam_path, "steamapps"),
                os.path.join(self.steam_path, "SteamApps"),
            ]
            
            for steamapps_path in steamapps_paths:
                if os.path.exists(steamapps_path):
                    manifest_pattern = os.path.join(steamapps_path, f"appmanifest_{appid}.acf")
                    for manifest_file in glob.glob(manifest_pattern):
                        try:
                            with open(manifest_file, 'r', encoding='utf-8', errors='ignore') as f:
                                content = f.read()
                                name_match = re.search(r'"name"\s*"([^"]+)"', content)
                                if name_match:
                                    return name_match.group(1)
                        except:
                            continue
        
        # Если не нашли, возвращаем AppID
        return f"Game (AppID: {appid})"
    
    def check_active_downloads(self) -> list:
        """
        Проверяет все активные загрузки Steam
        """
        active_downloads = []
        
        if not self.steam_path:
            return active_downloads
        
        # Ищем downloading папки
        steamapps_paths = [
            os.path.join(self.steam_path, "steamapps"),
            os.path.join(self.steam_path, "SteamApps"),
        ]
        
        for steamapps_path in steamapps_paths:
            if not os.path.exists(steamapps_path):
                continue
            
            # Ищем папки downloading
            downloading_pattern = os.path.join(steamapps_path, "downloading", "*")
            for downloading_folder in glob.glob(downloading_pattern):
                if os.path.isdir(downloading_folder):
                    appid = os.path.basename(downloading_folder)
                    game_name = self.get_game_name(appid)
                    active_downloads.append({
                        'appid': appid,
                        'name': game_name,
                        'path': downloading_folder
                    })
        
        return active_downloads
    
    def get_network_stats(self) -> Dict[str, float]:
        """
        Получает сетевую статистику через различные методы
        """
        stats = {
            'download_speed': 0.0,
            'download_speed_mbps': 0.0,
        }
        
        # Метод 1: Чтение из логов Steam
        log_stats = self.parse_download_stats()
        if log_stats['download_speed'] > 0:
            stats['download_speed'] = log_stats['download_speed']
            stats['download_speed_mbps'] = log_stats['download_speed'] * 8
        
        return stats
    
    def format_speed(self, speed_mbps: float) -> str:
        """Форматирует скорость в читаемый вид"""
        if speed_mbps >= 1000:
            return f"{speed_mbps/1000:.2f} GB/s"
        elif speed_mbps >= 1:
            return f"{speed_mbps:.2f} MB/s"
        else:
            return f"{speed_mbps*1024:.2f} KB/s"
    
    def format_size(self, bytes_val: int) -> str:
        """Форматирует размер в читаемый вид"""
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if bytes_val < 1024:
                return f"{bytes_val:.2f} {unit}"
            bytes_val /= 1024
        return f"{bytes_val:.2f} PB"
    
    def initialize(self) -> bool:
        """Инициализация мониторинга"""
        print(" Поиск Steam...")
        
        self.steam_path = self.find_steam_path()
        
        if not self.steam_path:
            print(" Steam не найден! Убедитесь, что Steam установлен.")
            print("   Возможные решения:")
            print("   - Укажите путь к Steam вручную через переменную окружения STEAM_PATH")
            print("   - Установите Steam в стандартную директорию")
            return False
        
        print(f" Steam найден: {self.steam_path}")
        
        self.content_logs_path = self.get_logs_directory()
        
        if not self.content_logs_path:
            print("️ Директория с логами не найдена, но продолжаем работу...")
        else:
            print(f" Логи: {self.content_logs_path}")
        
        return True
    
    def monitor(self, duration_minutes: int = 5, interval_seconds: int = 60):
        """
        Основной цикл мониторинга загрузок
        
        Args:
            duration_minutes: Длительность мониторинга в минутах
            interval_seconds: Интервал между проверками в секундах
        """
        print(f"\n{'='*60}")
        print(f" Мониторинг загрузок Steam запущен")
        print(f" Длительность: {duration_minutes} минут")
        print(f" Интервал: каждые {interval_seconds} секунд")
        print(f"{'='*60}\n")
        
        start_time = time.time()
        check_count = 0
        
        while True:
            current_time = time.time()
            elapsed_minutes = (current_time - start_time) / 60
            
            # Проверяем, не закончилось ли время
            if elapsed_minutes >= duration_minutes:
                print(f"\n{'='*60}")
                print(f" Мониторинг завершен! ({duration_minutes} минут истекли)")
                print(f"{'='*60}")
                break
            
            check_count += 1
            timestamp = datetime.now().strftime("%H:%M:%S")
            remaining = duration_minutes - elapsed_minutes
            
            print(f"\n{'─'*60}")
            print(f" Проверка #{check_count} | {timestamp} | Осталось: {remaining:.1f} мин")
            print(f"{'─'*60}")
            
            # Получаем информацию о загрузке
            download_info = self.parse_content_log()
            network_stats = self.get_network_stats()
            active_downloads = self.check_active_downloads()
            
            # Выводим информацию
            if active_downloads:
                print(f"🎮 Активные загрузки:")
                for i, download in enumerate(active_downloads, 1):
                    print(f"   {i}. {download['name']} (AppID: {download['appid']})")
            
            # Статус загрузки
            if download_info['status'] == 'downloading':
                print(f" Статус:  Активная загрузка")
            elif download_info['status'] == 'paused':
                print(f" Статус:   Загрузка на паузе")
            elif download_info['status'] == 'completed':
                print(f" Статус:  Загрузка завершена")
            else:
                print(f" Статус:  Нет активных загрузок")
            
            # Скорость загрузки
            speed = network_stats['download_speed']
            if speed > 0:
                print(f" Скорость: {self.format_speed(speed)}")
            else:
                print(f" Скорость: Н/Д (Steam может не писать скорость в логи)")
            
            # Информация об игре
            if download_info['game_name']:
                print(f" Текущая игра: {download_info['game_name']}")
            
            # Ждем до следующей проверки
            if elapsed_minutes < duration_minutes:
                time.sleep(interval_seconds)


def main():
    """Главная функция"""
    print("\n" + "="*60)
    print("Steam Download Monitor v1.0")
    print("="*60)
    
    # Создаем монитор
    monitor = SteamMonitor()
    
    # Инициализируем
    if not monitor.initialize():
        print("\n Не удалось инициализировать мониторинг")
        return 1
    
    # Запускаем мониторинг на 5 минут с интервалом в 1 минуту
    try:
        monitor.monitor(duration_minutes=5, interval_seconds=60)
    except KeyboardInterrupt:
        print("\n\n Мониторинг прерван пользователем")
        return 0
    
    return 0


if __name__ == "__main__":
    exit(main())
