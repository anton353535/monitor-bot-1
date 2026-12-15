
# ============================================================
# XT.COM RSI MONITOR
# WINDOWS 10 / 11
# USDT-M FUTURES
# ЧАСТЬ 1 ИЗ 3
# CONFIGURATION / NOTIFICATIONS
# ============================================================

import asyncio
import aiohttp
import json
import logging
import os
import time
import winsound

from logging.handlers import RotatingFileHandler
from winotify import Notification, audio


# ============================================================
# [XT.COM] API
# ============================================================

BASE_URL = "https://fapi.xt.com"

WS_URL = "wss://fstream.xt.com/ws/market"

EXCHANGE_INFO_ENDPOINT = (
    "/future/market/v3/public/symbol/list"
)

TICKERS_ENDPOINT = (
    "/future/market/v1/public/q/tickers"
)

KLINES_ENDPOINT = (
    "/future/market/v1/public/q/kline"
)


# ============================================================
# [TIMEFRAME]
# ============================================================

TIMEFRAME = "1m"
TIMEFRAMES = ("1m", "5m")
TIMEFRAME_MS = {"1m": 60_000, "5m": 300_000}

WS_COMPRESSION = 15


# ============================================================
# [FILES]
# ============================================================

CONFIG_FILE = "config.json"
LOG_FILE = "rsi_bot.log"


# ============================================================
# [HISTORY]
# ============================================================

HISTORY_LIMIT = 1500


# ============================================================
# [CONNECTION]
# ============================================================

RECONNECT_SECONDS = 10

WS_RECEIVE_TIMEOUT = 20

HEARTBEAT_SECONDS = 15

HTTP_TIMEOUT = 25


# ============================================================
# [EXCLUDED COINS]
# ============================================================

EXCLUDED_BASES = {
    "USDC",
    "FDUSD",
    "TUSD",
    "DAI",
    "USDP",
    "BUSD",
    "USDE",
    "USTC"
}


# ============================================================
# [SOUND]
# ============================================================

LONG_SOUND_1 = 900
LONG_SOUND_2 = 1200

SHORT_SOUND_1 = 300
SHORT_SOUND_2 = 200

SOUND_DURATION = 250


# ============================================================
# [CONFIGURATION]
# ============================================================

def load_config():

    if not os.path.isfile(CONFIG_FILE):

        raise FileNotFoundError(
            f"Не найден {CONFIG_FILE}"
        )

    with open(
        CONFIG_FILE,
        "r",
        encoding="utf-8"
    ) as file:

        cfg = json.load(file)

    required = [
        "symbols_mode",
        "symbols",
        "top_n",
        "timeframe",
        "rsi_periods",
        "lower_level",
        "upper_level",
        "notifications_enabled",
        "desktop_enabled",
        "sound_enabled",
        "log_max_mb",
        "refresh_symbols_minutes"
    ]

    for key in required:

        if key not in cfg:

            raise ValueError(
                f"Отсутствует настройка: {key}"
            )

    # --------------------------------------------------------
    # TIMEFRAME
    # --------------------------------------------------------

    if cfg["timeframe"] != TIMEFRAME:

        raise ValueError(
            "Поддерживается только 1m"
        )

    # --------------------------------------------------------
    # SYMBOLS
    # --------------------------------------------------------

    if cfg["symbols_mode"] not in (
        "custom",
        "top_volume"
    ):

        raise ValueError(
            "Неверный symbols_mode"
        )

    if not isinstance(cfg["symbols"], list):

        raise ValueError(
            "symbols должен быть списком"
        )

    cfg["symbols"] = list(dict.fromkeys(

        str(symbol)
        .strip()
        .lower()
        .replace("/", "_")

        for symbol in cfg["symbols"]

        if str(symbol).strip()

    ))

    cfg["top_n"] = int(cfg["top_n"])

    if not 1 <= cfg["top_n"] <= 100:

        raise ValueError(
            "top_n должен быть от 1 до 100"
        )

    if (
        cfg["symbols_mode"] == "custom"
        and not cfg["symbols"]
    ):

        raise ValueError(
            "Список symbols пуст"
        )

    # --------------------------------------------------------
    # RSI PERIODS
    # --------------------------------------------------------

    periods = cfg["rsi_periods"]

    if not isinstance(periods, list):

        raise ValueError(
            "rsi_periods должен быть списком"
        )

    periods = [int(x) for x in periods]

    if (
        not periods
        or any(x < 2 for x in periods)
        or len(periods) != len(set(periods))
    ):

        raise ValueError(
            "Неверные периоды RSI"
        )

    cfg["rsi_periods"] = sorted(periods)

    # --------------------------------------------------------
    # RSI LEVELS
    # --------------------------------------------------------

    lower = float(cfg["lower_level"])
    upper = float(cfg["upper_level"])

    if not 0 <= lower < upper <= 100:

        raise ValueError(
            "Неверные уровни RSI"
        )

    cfg["lower_level"] = lower
    cfg["upper_level"] = upper

    # --------------------------------------------------------
    # NOTIFICATIONS
    # --------------------------------------------------------

    for key in (
        "notifications_enabled",
        "desktop_enabled",
        "sound_enabled"
    ):

        if not isinstance(cfg[key], bool):

            raise ValueError(
                f"{key} должен быть true или false"
            )

    # --------------------------------------------------------
    # LOGGING
    # --------------------------------------------------------

    cfg["log_max_mb"] = int(cfg["log_max_mb"])

    if cfg["log_max_mb"] < 1:

        raise ValueError(
            "log_max_mb должен быть не менее 1"
        )

    # --------------------------------------------------------
    # SYMBOL REFRESH
    # --------------------------------------------------------

    cfg["refresh_symbols_minutes"] = int(
        cfg["refresh_symbols_minutes"]
    )

    if cfg["refresh_symbols_minutes"] < 1:

        raise ValueError(
            "refresh_symbols_minutes должен быть не менее 1"
        )

    return cfg


# ============================================================
# [LOGGING]
# ============================================================

def setup_logging(cfg):

    max_bytes = (
        cfg["log_max_mb"] * 1024 * 1024
    )

    handler = RotatingFileHandler(
        LOG_FILE,
        maxBytes=max_bytes,
        backupCount=0,
        encoding="utf-8"
    )

    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s | %(levelname)s | %(message)s"
        )
    )

    logging.basicConfig(
        level=logging.INFO,
        handlers=[handler],
        force=True
    )


# ============================================================
# [WINDOWS NOTIFICATIONS]
# ============================================================

def send_notification(
    cfg,
    symbol,
    direction,
    period,
    value,
    price,
    timeframe,
    candle_time
):

    if not cfg["notifications_enabled"]:
        return

    title = f"{symbol.upper()} | {direction}"
    candle_clock = time.strftime(
        "%H:%M:%S",
        time.localtime(candle_time / 1000)
    )

    message = (
        f"RSI {period}: {value:.2f}\n"
        f"Цена: {price}\n"
        f"Время свечи: {candle_clock} (локальное время ПК)\n"
        f"Таймфрейм: {'1 минута' if timeframe == '1m' else '5 минут'}"
    )

    # --------------------------------------------------------
    # DESKTOP TOAST
    # --------------------------------------------------------

    if cfg["desktop_enabled"]:

        try:

            toast = Notification(
                app_id="XT.com RSI Monitor",
                title=title,
                msg=message,
                duration="short"
            )

            toast.set_audio(
                audio.Silent,
                loop=False
            )

            toast.show()

        except Exception:

            logging.exception(
                "Ошибка Windows notification"
            )

    # --------------------------------------------------------
    # SOUND
    # --------------------------------------------------------

    if cfg["sound_enabled"]:

        try:

            if direction == "LONG":

                winsound.Beep(
                    LONG_SOUND_1,
                    SOUND_DURATION
                )

                winsound.Beep(
                    LONG_SOUND_2,
                    SOUND_DURATION
                )

            elif direction == "SHORT":

                winsound.Beep(
                    SHORT_SOUND_1,
                    SOUND_DURATION
                )

                winsound.Beep(
                    SHORT_SOUND_2,
                    SOUND_DURATION
                )

        except Exception:

            logging.exception(
                "Ошибка звукового сигнала"
            )

    # --------------------------------------------------------
    # CONSOLE
    # --------------------------------------------------------

    print(
        f"\n*** {symbol.upper()} {direction} "
        f"RSI {period}: {value:.2f} "
        f"PRICE: {price} "
        f"TIME: {candle_clock} "
        f"TIMEFRAME: {timeframe} ***",
        flush=True
    )


# ============================================================
# КОНЕЦ ЧАСТИ 1 ИЗ 3
# ============================================================





# ============================================================
# XT.COM RSI MONITOR
# ЧАСТЬ 2А ИЗ 2
# RSI / HTTP API / SYMBOLS
# ============================================================


# ============================================================
# [HTTP] НАСТРОЙКИ
# ============================================================

HTTP_TIMEOUT = 25


# ============================================================
# [RSI] WILDER RSI
# ============================================================

class WilderRSI:

    def __init__(self, period, closes):

        self.period = int(period)

        closes = [float(x) for x in closes]

        if len(closes) < self.period + 1:
            raise ValueError(
                f"Недостаточно свечей RSI {self.period}"
            )

        changes = [
            closes[i] - closes[i - 1]
            for i in range(1, len(closes))
        ]

        gains = [max(x, 0.0) for x in changes]
        losses = [max(-x, 0.0) for x in changes]

        self.avg_gain = (
            sum(gains[:self.period]) / self.period
        )

        self.avg_loss = (
            sum(losses[:self.period]) / self.period
        )

        for i in range(self.period, len(changes)):

            self.avg_gain = (
                self.avg_gain * (self.period - 1)
                + gains[i]
            ) / self.period

            self.avg_loss = (
                self.avg_loss * (self.period - 1)
                + losses[i]
            ) / self.period

        self.previous_close = closes[-1]
        self.value = self.calculate()

    def calculate(self):

        if self.avg_loss == 0:

            if self.avg_gain == 0:
                return 50.0

            return 100.0

        rs = self.avg_gain / self.avg_loss

        return 100.0 - (
            100.0 / (1.0 + rs)
        )

    def update(self, close):

        close = float(close)

        change = close - self.previous_close

        gain = max(change, 0.0)
        loss = max(-change, 0.0)

        self.avg_gain = (
            self.avg_gain * (self.period - 1)
            + gain
        ) / self.period

        self.avg_loss = (
            self.avg_loss * (self.period - 1)
            + loss
        ) / self.period

        self.previous_close = close
        self.value = self.calculate()

        return self.value


# ============================================================
# [TIME] НОРМАЛИЗАЦИЯ ВРЕМЕНИ
# ============================================================

def normalize_candle_time(value):

    timestamp = int(value)

    if timestamp < 10**12:
        timestamp *= 1000

    return timestamp


# ============================================================
# [HTTP] ПОЛУЧЕНИЕ JSON
# ============================================================

async def get_json(session, url, params=None):

    timeout = aiohttp.ClientTimeout(
        total=HTTP_TIMEOUT
    )

    async with session.get(
        url,
        params=params,
        timeout=timeout
    ) as response:

        response.raise_for_status()

        payload = await response.json()

    if not isinstance(payload, dict):

        raise ValueError(
            "XT.com вернул некорректный JSON"
        )

    return_code = payload.get("returnCode")

    if (
        return_code is not None
        and str(return_code) != "0"
    ):

        raise RuntimeError(
            f"Ошибка XT.com API: {payload}"
        )

    error = payload.get("error")

    if isinstance(error, dict):

        error_code = error.get("code")

        if error_code not in (
            None, "", 0, "0"
        ):

            raise RuntimeError(
                f"Ошибка XT.com API: {error}"
            )

    return payload


# ============================================================
# [SYMBOLS] ПОЛУЧЕНИЕ КОНТРАКТОВ XT.COM
# ============================================================

async def get_symbols(session, cfg):

    url = BASE_URL + EXCHANGE_INFO_ENDPOINT

    print(
        "[XT API] Запрашиваем список контрактов...",
        flush=True
    )

    info = await get_json(session, url)

    result = info.get("result", [])

    if isinstance(result, dict):

        result = result.get(
            "symbols",
            result.get("data", [])
        )

    if not isinstance(result, list):

        raise RuntimeError(
            "Некорректный формат списка контрактов: "
            + str(info)[:1500]
        )

    print(
        f"[XT API] Получено записей: {len(result)}",
        flush=True
    )

    if result:

        print(
            "[XT API] Пример контракта:",
            json.dumps(
                result[0],
                ensure_ascii=False
            )[:1500],
            flush=True
        )

    available = set()

    for item in result:

        if not isinstance(item, dict):
            continue

        symbol = str(
            item.get(
                "symbol",
                item.get("s", "")
            )
        ).lower().strip()

        if not symbol:
            continue

        base = str(
            item.get("baseCoin", "")
        ).upper().strip()

        quote = str(
            item.get("quoteCoin", "")
        ).upper().strip()

        parts = symbol.split("_")

        if len(parts) == 2:

            if not base:
                base = parts[0].upper()

            if not quote:
                quote = parts[1].upper()

        if quote != "USDT":
            continue

        if base in EXCLUDED_BASES:
            continue

        if base.endswith(
            ("UP", "DOWN", "BULL", "BEAR")
        ):
            continue

        contract_type = str(
            item.get("contractType", "")
        ).lower().strip()

        if contract_type not in (
            "perpetual",
            "perpetual_swap"
        ):
            continue

        state_value = item.get("state")

        if state_value is not None:

            status = str(state_value).upper()

            if status in (
                "OFFLINE",
                "CLOSED",
                "DELISTED",
                "DISABLED",
                "INACTIVE"
            ):
                continue

        available.add(symbol)

    print(
        f"[XT API] Найдено USDT perpetual: "
        f"{len(available)}",
        flush=True
    )

    if not available:

        raise RuntimeError(
            "XT.com вернул список, но подходящие "
            "USDT perpetual не найдены. "
            "Проверь пример контракта выше."
        )

    # --------------------------------------------------------
    # CUSTOM SYMBOLS
    # --------------------------------------------------------

    if cfg["symbols_mode"] == "custom":

        symbols = list(dict.fromkeys(

            str(s).lower().strip().replace("/", "_")

            for s in cfg["symbols"]

        ))

        if not symbols:

            raise ValueError(
                "Список пользовательских монет пуст"
            )

        invalid = [
            symbol for symbol in symbols
            if symbol not in available
        ]

        if invalid:

            raise ValueError(
                "Контракты отсутствуют или не являются "
                "USDT perpetual: "
                + ", ".join(invalid)
            )

        print(
            "[XT API] Пользовательские контракты проверены:",
            len(symbols),
            flush=True
        )

        return symbols

    # --------------------------------------------------------
    # TOP VOLUME
    # --------------------------------------------------------

    tickers = await get_json(
        session,
        BASE_URL + TICKERS_ENDPOINT
    )

    ticker_data = tickers.get("result", [])

    if isinstance(ticker_data, dict):

        ticker_data = ticker_data.get(
            "items",
            ticker_data.get("data", [])
        )

    if not isinstance(ticker_data, list):

        raise ValueError(
            "Некорректный формат тикеров XT.com"
        )

    ranked = []

    for ticker in ticker_data:

        if not isinstance(ticker, dict):
            continue

        symbol = str(
            ticker.get(
                "s",
                ticker.get("symbol", "")
            )
        ).lower()

        if symbol not in available:
            continue

        try:

            volume = float(
                ticker.get("v", 0)
            )

        except (TypeError, ValueError):

            continue

        if volume <= 0:
            continue

        ranked.append((symbol, volume))

    ranked.sort(
        key=lambda x: x[1],
        reverse=True
    )

    selected = ranked[:int(cfg["top_n"])]

    if not selected:

        raise RuntimeError(
            "Не удалось получить TOP контрактов XT.com"
        )

    return [
        symbol for symbol, volume in selected
    ]


# ============================================================
# КОНЕЦ ЧАСТИ 2А
# ============================================================


# ============================================================
# XT.COM RSI MONITOR
# ЧАСТЬ 2Б ИЗ 2
# HISTORY / INITIALIZATION / SIGNALS / RECOVERY
# ============================================================


# ============================================================
# [HISTORY] ЗАГРУЗКА ЗАКРЫТЫХ МИНУТНЫХ СВЕЧЕЙ
# ============================================================

async def load_history(session, symbol, timeframe):

    payload = await get_json(
        session,
        BASE_URL + KLINES_ENDPOINT,
        {
            "symbol": symbol,
            "interval": timeframe,
            "limit": HISTORY_LIMIT
        }
    )

    data = payload.get("result", [])

    if isinstance(data, dict):
        data = data.get("items", data.get("data", []))

    if not isinstance(data, list):
        raise ValueError(f"Некорректная история {symbol} {timeframe}")

    now_ms = int(time.time() * 1000)
    timeframe_ms = TIMEFRAME_MS[timeframe]
    unique = {}

    for candle in data:
        try:
            if isinstance(candle, dict):
                candle_time = normalize_candle_time(candle["t"])
                close = float(candle["c"])
            elif isinstance(candle, (list, tuple)):
                candle_time = normalize_candle_time(candle[0])
                close = float(candle[4])
            else:
                continue
        except (KeyError, IndexError, TypeError, ValueError):
            continue

        if close <= 0 or candle_time + timeframe_ms > now_ms:
            continue
        unique[candle_time] = close

    candles = [
        {"time": timestamp, "close": close}
        for timestamp, close in sorted(unique.items())
    ]

    if not candles:
        raise RuntimeError(f"Нет закрытых свечей XT.com: {symbol} {timeframe}")

    return candles[-HISTORY_LIMIT:]


# ============================================================
# [RSI] ИНИЦИАЛИЗАЦИЯ КОНТРАКТА
# ============================================================

async def initialize_symbol(
    session,
    symbol,
    periods,
    timeframe
):

    candles = await load_history(session, symbol, timeframe)
    closes = [candle["close"] for candle in candles]

    if len(closes) < max(periods) + 2:
        raise ValueError(f"Недостаточно истории RSI: {symbol} {timeframe}")

    indicators = {
        period: WilderRSI(period, closes)
        for period in periods
    }

    return {
        "indicators": indicators,
        "last_candle": candles[-1]["time"],
        "ws_candle_time": None,
        "ws_close": None
    }


# ============================================================
# [SIGNALS] ОБРАБОТКА ЗАКРЫТОЙ СВЕЧИ
# ============================================================

def process_candle(
    cfg,
    symbol,
    close,
    candle_time,
    state,
    timeframe,
    notify=True
):

    if symbol not in state or timeframe not in state[symbol]:
        return

    item = state[symbol][timeframe]
    if candle_time <= item["last_candle"]:
        return

    lower = cfg["lower_level"]
    upper = cfg["upper_level"]
    results = []

    for period, indicator in item["indicators"].items():
        previous = indicator.value
        current = indicator.update(close)
        results.append((period, current))

        if not notify:
            continue

        # LONG отслеживается только на 1m.
        if timeframe == "1m" and previous > lower and current <= lower:
            send_notification(
                cfg, symbol, "LONG", period, current, close, timeframe, candle_time
            )
            logging.info("%s LONG RSI%d %.4f PRICE %.10f TF %s", symbol, period, current, close, timeframe)

        # SHORT отслеживается только на 5m.
        elif timeframe == "5m" and previous < upper and current >= upper:
            send_notification(
                cfg, symbol, "SHORT", period, current, close, timeframe, candle_time
            )
            logging.info("%s SHORT RSI%d %.4f PRICE %.10f TF %s", symbol, period, current, close, timeframe)

    item["last_candle"] = candle_time
    print(
        f"{symbol:14} {timeframe} PRICE: {close:<16} "
        + " | ".join(f"RSI {period}: {value:.2f}" for period, value in results),
        flush=True
    )


# ============================================================
# [RECOVERY] ПОЛНАЯ ПЕРЕСБОРКА RSI
# ============================================================

def rebuild_symbol(
    symbol,
    candles,
    periods,
    state,
    timeframe
):

    closes = [candle["close"] for candle in candles]
    if len(closes) < max(periods) + 2:
        raise RuntimeError(f"Недостаточно данных для RSI: {symbol} {timeframe}")

    indicators = {
        period: WilderRSI(period, closes)
        for period in periods
    }

    state[symbol][timeframe] = {
        "indicators": indicators,
        "last_candle": candles[-1]["time"],
        "ws_candle_time": None,
        "ws_close": None
    }


# ============================================================
# [RECOVERY] ВОССТАНОВЛЕНИЕ ПРОПУЩЕННЫХ СВЕЧЕЙ
# ============================================================

async def recover_symbol(
    session,
    symbol,
    cfg,
    state,
    timeframe
):

    item = state[symbol][timeframe]
    candles = await load_history(session, symbol, timeframe)
    missing = [candle for candle in candles if candle["time"] > item["last_candle"]]

    if not missing:
        return

    timeframe_ms = TIMEFRAME_MS[timeframe]
    expected = item["last_candle"] + timeframe_ms
    contiguous = True

    for candle in missing:
        if candle["time"] != expected:
            contiguous = False
            break
        expected += timeframe_ms

    if contiguous:
        print(f"[RECOVERY] {symbol} {timeframe}: восстанавливаем {len(missing)} свечей", flush=True)
        for candle in missing:
            process_candle(cfg, symbol, candle["close"], candle["time"], state, timeframe, notify=False)
        return

    logging.warning("%s %s: разрыв истории. Выполняется пересборка RSI.", symbol, timeframe)
    print(f"[RECOVERY] {symbol} {timeframe}: разрыв истории, пересборка RSI без старых сигналов", flush=True)
    rebuild_symbol(symbol, candles, cfg["rsi_periods"], state, timeframe)


# ============================================================
# [RECOVERY] ВСЕ КОНТРАКТЫ
# ============================================================

async def recover_all(
    session,
    cfg,
    state
):

    for symbol in list(state.keys()):
        for timeframe in TIMEFRAMES:
            try:
                await recover_symbol(session, symbol, cfg, state, timeframe)
            except Exception as error:
                logging.exception("Ошибка восстановления %s %s", symbol, timeframe)
                print(f"[RECOVERY] Ошибка {symbol} {timeframe}: {error}", flush=True)
                raise


# ============================================================
# КОНЕЦ ЧАСТИ 2Б
# ============================================================









# ============================================================
# XT.COM RSI MONITOR
# ЧАСТЬ 3А ИЗ 3
# HEARTBEAT / KLINE / WEBSOCKET
# ============================================================


# ============================================================
# [WEBSOCKET] HEARTBEAT
# ============================================================

async def websocket_heartbeat(ws):

    while not ws.closed:

        try:

            await ws.send_str("ping")

            await asyncio.sleep(15)

        except asyncio.CancelledError:

            raise

        except Exception:

            logging.exception(
                "Ошибка WebSocket heartbeat"
            )

            return


# ============================================================
# [WEBSOCKET] ОБРАБОТКА KLINE
# ============================================================

async def handle_kline(
    session,
    symbol,
    data,
    cfg,
    state,
    timeframe
):

    if symbol not in state or timeframe not in state[symbol]:
        return

    try:
        candle_time = normalize_candle_time(data["t"])
        close = float(data["c"])
    except (KeyError, TypeError, ValueError):
        logging.warning("Некорректная KLINE: %s %s %s", symbol, timeframe, data)
        return

    if close <= 0:
        return

    item = state[symbol][timeframe]
    previous_time = item.get("ws_candle_time")

    if previous_time is None:
        item["ws_candle_time"] = candle_time
        item["ws_close"] = close
        return

    if candle_time == previous_time:
        item["ws_close"] = close
        return

    if candle_time < previous_time:
        return

    previous_close = item["ws_close"]
    if previous_time > item["last_candle"]:
        process_candle(cfg, symbol, previous_close, previous_time, state, timeframe)

    timeframe_ms = TIMEFRAME_MS[timeframe]
    expected_next = previous_time + timeframe_ms

    if candle_time > expected_next:
        print(f"[RECOVERY] Пропуск свечей: {symbol} {timeframe}", flush=True)
        await recover_symbol(session, symbol, cfg, state, timeframe)

    item = state[symbol][timeframe]
    item["ws_candle_time"] = candle_time
    item["ws_close"] = close


# ============================================================
# [MONITOR] ИНИЦИАЛИЗАЦИЯ МОНИТОРИНГА
# ============================================================

async def monitor(
    session,
    symbols,
    cfg,
    state
):

    periods = [int(p) for p in cfg["rsi_periods"]]
    symbols_to_initialize = [
        (symbol, timeframe)
        for symbol in symbols
        for timeframe in TIMEFRAMES
        if timeframe not in state.get(symbol, {})
    ]

    if symbols_to_initialize:
        print("\n[HISTORY] Загружаем историю XT.com для 1m и 5m...", flush=True)
        jobs = symbols_to_initialize
        results = await asyncio.gather(
            *[
                initialize_symbol(session, symbol, periods, timeframe)
                for symbol, timeframe in jobs
            ],
            return_exceptions=True
        )

        for (symbol, timeframe), result in zip(jobs, results):
            if isinstance(result, Exception):
                logging.error("Ошибка инициализации %s %s: %s", symbol, timeframe, result)
                print(f"[HISTORY] Ошибка {symbol} {timeframe}: {result}", flush=True)
                continue

            state.setdefault(symbol, {})[timeframe] = result
            print(f"[HISTORY] Готова: {symbol} {timeframe}", flush=True)

    active = [symbol for symbol in symbols if symbol in state and all(tf in state[symbol] for tf in TIMEFRAMES)]
    if not active:
        raise RuntimeError("Нет доступных монет для мониторинга на обоих таймфреймах")

    print("\n[RECOVERY] Проверяем историю свечей 1m и 5m...", flush=True)
    await recover_all(session, cfg, {symbol: state[symbol] for symbol in active})

    print("\n[WEBSOCKET] Подключение:", WS_URL, flush=True)
    heartbeat_task = None

    try:
        async with session.ws_connect(
            WS_URL,
            compress=WS_COMPRESSION,
            heartbeat=None,
            autoping=True,
            receive_timeout=60
        ) as ws:
            print("[WEBSOCKET] СОЕДИНЕНИЕ УСТАНОВЛЕНО!", flush=True)

            params = [
                f"kline@{symbol},{timeframe}"
                for symbol in active
                for timeframe in TIMEFRAMES
            ]
            subscribe_message = {
                "method": "SUBSCRIBE",
                "params": params,
                "id": "rsi_monitor"
            }
            await ws.send_json(subscribe_message)
            print("[WEBSOCKET] Подписок отправлено:", len(params), "(1m + 5m)", flush=True)

            heartbeat_task = asyncio.create_task(websocket_heartbeat(ws))
            first_message = True

            while True:
                msg = await ws.receive()

                if msg.type == aiohttp.WSMsgType.TEXT:
                    raw = msg.data
                    if raw == "pong":
                        continue
                    if raw == "ping":
                        await ws.send_str("pong")
                        continue

                    try:
                        payload = json.loads(raw)
                    except json.JSONDecodeError:
                        logging.warning("Некорректный JSON XT.com: %s", raw[:500])
                        continue

                    if not isinstance(payload, dict):
                        continue

                    if str(payload.get("id")) == "rsi_monitor" and "code" in payload:
                        if str(payload["code"]) != "0":
                            raise ConnectionError("Ошибка подписки XT.com: " + str(payload))
                        print("[WEBSOCKET] Подписка подтверждена!", flush=True)
                        continue

                    if payload.get("topic") != "kline":
                        continue

                    data = payload.get("data", {})
                    if not isinstance(data, dict):
                        continue

                    event = str(payload.get("event", ""))
                    try:
                        subscription = event.split("@", 1)[1]
                        symbol_part, timeframe = subscription.split(",", 1)
                        symbol = symbol_part.lower()
                    except (IndexError, ValueError):
                        symbol = str(data.get("s", "")).lower()
                        timeframe = str(data.get("i", data.get("interval", ""))).lower()

                    if symbol not in active or timeframe not in TIMEFRAMES:
                        continue

                    if first_message:
                        print("[WEBSOCKET] Первые рыночные данные получены!", flush=True)
                        first_message = False

                    await handle_kline(session, symbol, data, cfg, state, timeframe)

                elif msg.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.CLOSING):
                    raise ConnectionError("XT.COM закрыл WebSocket")
                elif msg.type == aiohttp.WSMsgType.ERROR:
                    raise ConnectionError("Ошибка WebSocket XT.com: " + str(ws.exception()))
                elif msg.type == aiohttp.WSMsgType.BINARY:
                    logging.warning("Получено бинарное сообщение XT.com")

    finally:
        if heartbeat_task is not None:
            heartbeat_task.cancel()
            try:
                await heartbeat_task
            except asyncio.CancelledError:
                pass


# ============================================================
# КОНЕЦ ЧАСТИ 3А
# ПРОДОЛЖЕНИЕ В ЧАСТИ 3Б
# ============================================================

# ============================================================
# XT.COM RSI MONITOR
# ЧАСТЬ 3Б ИЗ 3
# ГЛАВНЫЙ ЦИКЛ / ПЕРЕПОДКЛЮЧЕНИЕ / ЗАПУСК
# ============================================================


# ============================================================
# [ГЛАВНЫЙ ЦИКЛ]
# ============================================================

async def main():

    cfg = load_config()

    setup_logging(cfg)

    print("\n======================================")
    print(" XT.COM USDT-M FUTURES RSI MONITOR")
    print("======================================")

    print(
        "[МОНЕТЫ]",
        cfg["symbols_mode"]
    )

    print(
        "[ТАЙМФРЕЙМ]",
        "LONG 1m / SHORT 5m"
    )

    print(
        "[ПЕРИОДЫ RSI]",
        cfg["rsi_periods"]
    )

    print(
        "[УРОВНИ RSI]",
        cfg["lower_level"],
        cfg["upper_level"]
    )

    print(
        "[УВЕДОМЛЕНИЯ]",
        cfg["notifications_enabled"]
    )

    print(
        "[ЗВУК]",
        cfg["sound_enabled"]
    )

    print("[БИРЖА] XT.COM")
    print("[РЕЖИМ] ТОЛЬКО МОНИТОРИНГ")
    print("[ТОРГОВЛЯ] ОТКЛЮЧЕНА")

    print("======================================")

    timeout = aiohttp.ClientTimeout(
        total=None
    )

    # Состояние RSI сохраняется
    # между переподключениями.

    state = {}

    last_symbols_refresh = 0

    async with aiohttp.ClientSession(
        timeout=timeout
    ) as session:

        while True:

            try:

                now = time.monotonic()

                # --------------------------------------------
                # [МОНЕТЫ] ОБНОВЛЕНИЕ СПИСКА
                # --------------------------------------------

                if (
                    not state
                    or now - last_symbols_refresh
                    >= cfg["refresh_symbols_minutes"] * 60
                ):

                    print(
                        "\n[XT API] Запрашиваем список контрактов...",
                        flush=True
                    )

                    symbols = await get_symbols(
                        session,
                        cfg
                    )

                    last_symbols_refresh = now

                    print(
                        "\n[МОНЕТЫ] Текущий список:",
                        flush=True
                    )

                    print(
                        ", ".join(symbols),
                        flush=True
                    )

                else:

                    symbols = list(state.keys())

                # --------------------------------------------
                # [МОНИТОРИНГ]
                # --------------------------------------------

                await monitor(
                    session,
                    symbols,
                    cfg,
                    state
                )

            except asyncio.CancelledError:

                raise

            except Exception as error:

                logging.exception(
                    "Ошибка главного цикла XT.com"
                )

                print(
                    "\n[ПОДКЛЮЧЕНИЕ] Ошибка:",
                    error,
                    flush=True
                )

                print(
                    f"[ПОДКЛЮЧЕНИЕ] Повтор через "
                    f"{RECONNECT_SECONDS} секунд...",
                    flush=True
                )

                await asyncio.sleep(
                    RECONNECT_SECONDS
                )


# ============================================================
# [ЗАПУСК ПРОГРАММЫ]
# ============================================================

if __name__ == "__main__":

    try:

        asyncio.run(main())

    except KeyboardInterrupt:

        print(
            "\n[МОНИТОРИНГ] "
            "Программа остановлена пользователем.",
            flush=True
        )

    except Exception:

        logging.exception(
            "Критическая ошибка программы"
        )

        raise


# ============================================================
# КОНЕЦ ФАЙЛА rsi_bot.py
# ============================================================

