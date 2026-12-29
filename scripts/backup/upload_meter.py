"""Progresso do envio de vídeos ao Telegram, gravado para o painel ler.

A API do Telegram Drive não informa o quanto já saiu para o Telegram: o que ela chama de progresso é só a entrega do arquivo ao aplicativo, em 127.0.0.1.
A medição usada aqui é a dos bytes que saem do processo do aplicativo (nettop, no macOS). Sem isso, a segunda fase é uma estimativa pela média dos envios anteriores, e vem marcada como tal.
"""

import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

# Situação lida pelo painel; fica com os vídeos, fora do git
STATE_NAME = ".upload.json"
# Bytes e duração dos envios que a rede mediu, para estimar quando ela não puder ser medida
HISTORY_NAME = ".upload-speed.json"
# Média da velocidade, em segundos
SPEED_WINDOW = 8
# Abaixo disto, depois da entrega local, a rede não está medindo o envio
QUIET_BYTES = 64 * 1024
# Silêncio da rede, depois da entrega ao aplicativo, até trocar para a estimativa
QUIET_SECONDS = 20
# A barra medida não chega a 100 antes de a API confirmar o arquivo
CAP = 99
# Envios guardados para a média
HISTORY_LIMIT = 30


def state_path(folder):
    """Arquivo de progresso de uma biblioteca.

    Args:
        folder (Path): Pasta dos vídeos de stock.

    Returns:
        Path: O arquivo.
    """
    return Path(folder) / STATE_NAME


def write_json(path, data):
    """Grava JSON de uma vez: quem lê no meio não pega um arquivo pela metade.

    Args:
        path (Path): Destino.
        data (dict): Conteúdo.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data), encoding="utf8")
    os.replace(temporary, path)


def read_json(path):
    """Lê um JSON, ou vazio se ele não existir ou estiver quebrado.

    Args:
        path (Path): O arquivo.

    Returns:
        dict: O conteúdo.
    """
    try:
        return json.loads(Path(path).read_text(encoding="utf8"))
    except (OSError, ValueError):
        return {}


def parse_bytes_out(line):
    """Tira os bytes de saída de uma linha do nettop em CSV.

    Args:
        line (str): Uma linha.

    Returns:
        int | None: O total acumulado, ou None se a linha não for de um processo.
    """
    parts = [part for part in line.split(",") if part.strip()]
    if len(parts) >= 2 and parts[-1].strip().isdigit() and parts[0][:1].isalpha():
        return int(parts[-1])
    return None


def speed_of(samples, now, window=SPEED_WINDOW):
    """Bytes por segundo na janela recente.

    Args:
        samples (list): Pares (instante, bytes já contados neste arquivo).
        now (float): Instante atual.
        window (float): Segundos considerados.

    Returns:
        float: A velocidade; 0 se ainda não há o que comparar.
    """
    recent = [(moment, amount) for moment, amount in samples if now - moment <= window]
    if len(recent) < 2 or recent[-1][0] == recent[0][0]:
        return 0.0
    return max(0.0, (recent[-1][1] - recent[0][1]) / (recent[-1][0] - recent[0][0]))


def history_speed(folder):
    """Velocidade média dos envios medidos antes, em bytes por segundo.

    Args:
        folder (Path): Pasta dos vídeos.

    Returns:
        float: A média; 0 se ainda não há histórico.
    """
    rows = read_json(Path(folder) / HISTORY_NAME)
    rows = rows if isinstance(rows, list) else []
    seconds = sum(float(row.get("seconds") or 0) for row in rows)
    if seconds <= 0:
        return 0.0
    return sum(int(row.get("bytes") or 0) for row in rows) / seconds


def remember_speed(folder, size, seconds):
    """Guarda a duração real de um envio medido.

    Args:
        folder (Path): Pasta dos vídeos.
        size (int): Bytes do arquivo.
        seconds (float): Segundos entre o começo do envio e a resposta da API.
    """
    if size <= 0 or seconds <= 0:
        return
    path = Path(folder) / HISTORY_NAME
    rows = read_json(path)
    rows = rows if isinstance(rows, list) else []
    rows.append({"bytes": int(size), "seconds": round(seconds, 2)})
    write_json(path, rows[-HISTORY_LIMIT:])


def listener_pid(port):
    """Processo que escuta a porta do Telegram Drive.

    Args:
        port (int): Porta local.

    Returns:
        int | None: O pid, ou None se o lsof não achar.
    """
    if not port or not shutil.which("lsof"):
        return None
    result = subprocess.run(["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN"], capture_output=True, text=True)
    for line in result.stdout.splitlines()[1:]:
        parts = line.split()
        if len(parts) > 1 and parts[1].isdigit():
            return int(parts[1])
    return None


def baseline_rate(pid, samples=2):
    """Bytes por segundo que o processo já enviava antes de começar.

    Args:
        pid (int): Processo do Telegram Drive.
        samples (int): Quantas leituras fazer.

    Returns:
        float: A taxa; 0 se não der para medir.
    """
    if not pid or not shutil.which("nettop"):
        return 0.0
    result = subprocess.run(["nettop", "-n", "-P", "-x", "-L", str(samples), "-s", "1", "-p", str(pid), "-J", "bytes_out"], capture_output=True, text=True)
    values = [value for value in (parse_bytes_out(line) for line in result.stdout.splitlines()) if value is not None]
    if len(values) < 2:
        return 0.0
    return max(0.0, (values[-1] - values[0]) / (len(values) - 1))


class NettopWatch:
    """Lê, em segundo plano, os bytes de saída de um processo."""

    def __init__(self, pid, on_total):
        """Guarda o processo e quem recebe cada leitura.

        Args:
            pid (int): Processo.
            on_total (Callable): Recebe o total acumulado de bytes de saída.
        """
        self.pid, self.on_total, self.proc = pid, on_total, None

    def start(self):
        """Começa a leitura; sem o nettop (fora do macOS), o progresso fica só na estimativa."""
        if not shutil.which("nettop"):
            return
        self.proc = subprocess.Popen(["nettop", "-n", "-P", "-x", "-L", "0", "-s", "1", "-p", str(self.pid), "-J", "bytes_out"], stdout=subprocess.PIPE, text=True)
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        """Entrega cada total novo.

        Returns:
            None: Nada.
        """
        for line in self.proc.stdout:
            value = parse_bytes_out(line)
            if value is not None:
                self.on_total(value)

    def close(self):
        """Para a leitura."""
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()


class UploadProgress:
    """Estado de um lote, atualizado no disco a cada mudança."""

    def __init__(self, folder, beat=True):
        """Prepara a pasta e, se pedido, o relógio que atualiza a estimativa.

        Args:
            folder (Path): Pasta dos vídeos de stock.
            beat (bool): Atualiza sozinho a cada segundo. Os testes dispensam.
        """
        self.folder = Path(folder)
        self.beat = beat
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.status = "idle"
        self.phase = "preparando"
        self.source = "rede"
        self.total = 0
        self.batch_bytes = 0
        self.sent_count = 0
        self.sent_bytes = 0
        self.failed = 0
        self.name = ""
        self.file_bytes = 0
        self.network_sent = 0
        self.local_done = None
        self.file_started = None
        self.pause_until = 0
        self.rate = 0.0
        self.origin = None
        self.samples = []
        self.started = 0.0
        self.measured = True

    def begin(self, videos):
        """Abre um lote.

        Args:
            videos (list): Cada item tem name e bytes.
        """
        self.total = len(videos)
        self.batch_bytes = sum(int(video["bytes"]) for video in videos)
        self.status, self.started = "running", time.time()
        self.sent_count = self.sent_bytes = self.failed = 0
        if self.beat:
            threading.Thread(target=self._beat, daemon=True).start()
        self.publish()

    def set_rate(self, rate):
        """Guarda o que o processo já enviava antes do lote.

        Args:
            rate (float): Bytes por segundo.
        """
        self.rate = max(0.0, float(rate))

    def unmeasured(self):
        """Marca que a rede não vai ser lida: a segunda fase será estimada."""
        self.measured = False
        self.source = "estimado"

    def start_file(self, name, size):
        """Passa para o próximo arquivo.

        Args:
            name (str): Nome.
            size (int): Bytes.
        """
        with self.lock:
            self.name, self.file_bytes = name, int(size)
            self.network_sent = 0
            self.local_done = self.origin = None
            self.samples = []
            self.file_started = time.time()
            self.pause_until = 0
            self.phase = "preparando"
            self.source = "rede" if self.measured else "estimado"
        self.publish()

    def local(self, fraction):
        """Registra que o arquivo foi entregue ao aplicativo.

        Args:
            fraction (float): Fração lida do disco, de 0 a 1.
        """
        if fraction >= 1 and self.local_done is None:
            with self.lock:
                self.local_done = time.time()
                if self.phase == "preparando":
                    self.phase = "enviando"
            self.publish()

    def network(self, total_out, now=None):
        """Conta os bytes que saíram do processo desde o começo deste arquivo.

        Args:
            total_out (int): Total acumulado do processo.
            now (float): Instante; sem ele, o atual.
        """
        now = time.time() if now is None else now
        with self.lock:
            if self.origin is None:
                self.origin = total_out
            elapsed = max(0.0, now - (self.file_started or now))
            sent = max(0, int(total_out - self.origin - self.rate * elapsed))
            self.network_sent = sent
            self.samples.append((now, sent))
            if self.phase == "preparando" and sent > 0:
                self.phase = "enviando"
        self.publish(now)

    def pause(self, seconds):
        """O Telegram pediu espera.

        Args:
            seconds (int): Segundos até a próxima tentativa.
        """
        with self.lock:
            self.pause_until = time.time() + int(seconds)
            self.phase = "pausado"
        self.publish()

    def file_done(self, size, seconds=0):
        """Fecha um arquivo que chegou.

        Args:
            size (int): Bytes dele.
            seconds (float): Duração real, quando a rede foi medida; 0 não entra na média.
        """
        with self.lock:
            self.sent_count += 1
            self.sent_bytes += int(size)
            self.network_sent = int(size)
            self.phase = "enviando"
        if seconds > 0 and self.source == "rede":
            remember_speed(self.folder, size, seconds)
        self.publish()

    def finish(self, failed=0):
        """Encerra o lote.

        Args:
            failed (int): Quantos não subiram.
        """
        self.stop.set()
        with self.lock:
            if self.status == "done":
                return
            self.failed = int(failed)
            self.status, self.phase = "done", "concluido"
        self.publish()

    def _beat(self):
        """Atualiza a estimativa enquanto o lote anda.

        Returns:
            None: Nada.
        """
        while not self.stop.wait(1):
            self.publish()

    def shown_sent(self, now):
        """Bytes deste arquivo que a barra pode mostrar, sem passar do tamanho e sem chegar a 100 antes da hora.

        Args:
            now (float): Instante.

        Returns:
            int: Os bytes.
        """
        if not self.file_bytes:
            return 0
        if self.source == "estimado":
            elapsed = max(0.0, now - (self.local_done or now))
            return min(self.file_bytes - 1, int(history_speed(self.folder) * elapsed))
        return min(self.file_bytes, self.network_sent)

    def publish(self, now=None):
        """Recalcula e grava o estado.

        Args:
            now (float): Instante; sem ele, o atual.
        """
        now = time.time() if now is None else now
        with self.lock:
            if self.status == "idle":
                return
            self._maybe_estimate(now)
            sent = self.file_bytes if self.status == "done" else self.shown_sent(now)
            limit = self.file_bytes or 1
            percent = 100 if self.status == "done" or (self.file_bytes and sent >= self.file_bytes and self.phase == "concluido") else min(CAP, int(100 * sent / limit))
            if self.status == "running" and self.file_bytes and self.sent_count < self.total:
                percent = min(CAP, int(100 * min(sent, self.file_bytes) / self.file_bytes)) if self.file_bytes else 0
            done = self.sent_bytes + (0 if self.status == "done" else min(sent, self.file_bytes))
            paused = now < self.pause_until and self.status == "running"
            elapsed = max(0.0, now - self.started)
            if self.status == "done":
                speed = (self.sent_bytes / elapsed) if elapsed and self.sent_bytes else 0
            elif paused:
                speed = None
            elif self.source == "estimado":
                speed = history_speed(self.folder) or None
            else:
                speed = speed_of(self.samples, now)
            remaining = max(0, self.file_bytes - sent)
            eta = int(remaining / speed) if speed else None
            data = {
                "status": self.status, "phase": "pausado" if paused else self.phase,
                "source": self.source, "current_name": self.name, "current_index": min(self.total, self.sent_count + (0 if self.status == "done" else 1)),
                "current_count": self.total, "file_bytes": self.file_bytes, "file_sent": sent, "file_percent": 100 if self.status == "done" else percent,
                "batch_bytes": self.batch_bytes, "batch_done": min(self.batch_bytes, done),
                "batch_percent": int(100 * min(self.batch_bytes, done) / self.batch_bytes) if self.batch_bytes else 0,
                "speed": speed, "eta": None if now < self.pause_until else eta, "pause_until": self.pause_until or None,
                "sent_count": self.sent_count, "sent_bytes": self.sent_bytes, "failed": self.failed,
                "started": self.started, "updated": now, "elapsed": round((now if self.status == "running" else now) - self.started, 1),
            }
        write_json(state_path(self.folder), data)

    def _maybe_estimate(self, now):
        """Troca para a estimativa se a rede não andou depois da entrega local.

        Args:
            now (float): Instante.
        """
        if not self.measured or self.source == "estimado" or not self.local_done or now < self.pause_until:
            return
        if now - self.local_done > QUIET_SECONDS and self.network_sent < QUIET_BYTES:
            self.source = "estimado"
            self.phase = "enviando"
