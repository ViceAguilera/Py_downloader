"""Descargador simple de YouTube a MP3/MP4 usando yt-dlp + ffmpeg."""

import ctypes
import json
import os
import queue
import re
import shutil
import subprocess
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, ttk

CARPETA_DESTINO = Path.home() / "Downloads" / "musica"
ICONO = Path(__file__).with_name("assets") / "icono.ico"
HISTORIAL = Path(os.environ.get("APPDATA", Path.home())) / "descargador-yt" / "historial.json"
MAX_HISTORIAL = 30
PCT_RE = re.compile(r"^PCT\s+([\d.]+)%")
FIN_PREFIJO = "FIN "

# Evita que se abra una ventana de consola por cada descarga en Windows.
SIN_CONSOLA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def construir_comando(ytdlp: str, url: str, formato: str, carpeta: Path) -> list[str]:
    comando = [
        ytdlp,
        "--no-playlist",
        "--newline",
        "--no-quiet",
        "--encoding", "utf-8",
        "--progress-template", "download:PCT %(progress._percent_str)s",
        # Ruta final y duración en segundos, para el historial.
        "--print", f"after_move:{FIN_PREFIJO}%(filepath)s|%(duration)s",
        "-o", str(carpeta / "%(title)s.%(ext)s"),
    ]
    if formato == "mp3":
        comando += [
            "-x", "--audio-format", "mp3", "--audio-quality", "0",
            "--embed-thumbnail", "--embed-metadata",
        ]
    else:
        # H.264 primero: AV1/VP9 no se reproducen en todos los reproductores de Windows.
        comando += [
            "-f", "bv*[vcodec^=avc1]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b",
            "--merge-output-format", "mp4",
        ]
    # "--" impide que una URL que empiece con "-" se interprete como opción.
    return comando + ["--", url]


def formatear_duracion(segundos) -> str:
    try:
        total = round(float(segundos))
    except (TypeError, ValueError):
        return "—"
    horas, resto = divmod(total, 3600)
    minutos, segs = divmod(resto, 60)
    return f"{horas}:{minutos:02}:{segs:02}" if horas else f"{minutos}:{segs:02}"


def cargar_historial() -> list[dict]:
    try:
        datos = json.loads(HISTORIAL.read_text(encoding="utf-8"))
        return datos if isinstance(datos, list) else []
    except (OSError, ValueError):
        return []


def guardar_historial(entradas: list[dict]) -> None:
    try:
        HISTORIAL.parent.mkdir(parents=True, exist_ok=True)
        HISTORIAL.write_text(json.dumps(entradas, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass  # el historial es un extra: si no se puede guardar, la descarga igual sirve


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Descargador YouTube")
        self.geometry("720x500")
        self.minsize(560, 420)
        if ICONO.exists():
            self.iconbitmap(default=str(ICONO))
        self.eventos: queue.Queue = queue.Queue()
        self.ytdlp = shutil.which("yt-dlp")
        self.historial = cargar_historial()

        marco = ttk.Frame(self, padding=16)
        marco.pack(fill="both", expand=True)

        ttk.Label(marco, text="Link del video").pack(anchor="w")
        self.url = tk.StringVar()
        entrada = ttk.Entry(marco, textvariable=self.url)
        entrada.pack(fill="x", pady=(4, 10))
        entrada.focus()
        entrada.bind("<Return>", lambda _e: self.descargar())

        fila = ttk.Frame(marco)
        fila.pack(fill="x")
        self.formato = tk.StringVar(value="mp3")
        ttk.Radiobutton(fila, text="MP3 (audio)", value="mp3", variable=self.formato).pack(side="left")
        ttk.Radiobutton(fila, text="MP4 (video)", value="mp4", variable=self.formato).pack(side="left", padx=12)
        ttk.Button(fila, text="Abrir carpeta", command=self.abrir_carpeta).pack(side="right")
        self.boton_en = ttk.Button(fila, text="Descargar en…", command=self.descargar_en)
        self.boton_en.pack(side="right", padx=(0, 8))
        self.boton = ttk.Button(fila, text="Descargar", command=self.descargar)
        self.boton.pack(side="right", padx=(0, 8))

        self.progreso = ttk.Progressbar(marco, maximum=100)
        self.progreso.pack(fill="x", pady=(14, 6))
        self.estado = tk.StringVar()
        ttk.Label(marco, textvariable=self.estado, wraplength=680).pack(anchor="w")

        ttk.Label(marco, text=f"Destino: {CARPETA_DESTINO}", foreground="gray").pack(anchor="w", side="bottom")
        self.construir_historial(marco)

        if self.ytdlp:
            self.estado.set("Pega un link y presiona Descargar.")
        else:
            self.estado.set("No encuentro yt-dlp. Instálalo con: winget install yt-dlp.yt-dlp")
            self.boton.state(["disabled"])
            self.boton_en.state(["disabled"])

        self.after(100, self.procesar_eventos)

    def construir_historial(self, marco: ttk.Frame) -> None:
        cabecera = ttk.Frame(marco)
        cabecera.pack(fill="x", pady=(14, 4))
        ttk.Label(cabecera, text="Últimas descargas").pack(side="left")
        ttk.Label(cabecera, text="Doble clic: mostrar en la carpeta", foreground="gray").pack(side="right")

        contenedor = ttk.Frame(marco)
        contenedor.pack(fill="both", expand=True, pady=(0, 8))
        columnas = ("titulo", "ext", "duracion", "ubicacion")
        self.tabla = ttk.Treeview(contenedor, columns=columnas, show="headings", height=6, selectmode="browse")
        for col, texto, ancho, estirar in (
            ("titulo", "Título", 240, True),
            ("ext", "Ext.", 50, False),
            ("duracion", "Duración", 70, False),
            ("ubicacion", "Ubicación", 260, True),
        ):
            self.tabla.heading(col, text=texto, anchor="w")
            self.tabla.column(col, width=ancho, minwidth=40, stretch=estirar, anchor="w")
        barra = ttk.Scrollbar(contenedor, orient="vertical", command=self.tabla.yview)
        self.tabla.configure(yscrollcommand=barra.set)
        self.tabla.pack(side="left", fill="both", expand=True)
        barra.pack(side="right", fill="y")
        self.tabla.bind("<Double-1>", lambda _e: self.mostrar_seleccion())
        self.tabla.bind("<Return>", lambda _e: self.mostrar_seleccion())
        self.refrescar_historial()

    def refrescar_historial(self) -> None:
        self.tabla.delete(*self.tabla.get_children())
        for i, item in enumerate(self.historial):
            ruta = Path(item.get("ruta", ""))
            self.tabla.insert("", "end", iid=str(i), values=(
                ruta.stem,
                ruta.suffix.lstrip(".").upper(),
                formatear_duracion(item.get("duracion")),
                str(ruta.parent),
            ))

    def agregar_historial(self, ruta: str, duracion: str) -> None:
        entrada = {"ruta": ruta, "duracion": duracion, "fecha": datetime.now().isoformat(timespec="seconds")}
        self.historial = [entrada] + [h for h in self.historial if h.get("ruta") != ruta][: MAX_HISTORIAL - 1]
        guardar_historial(self.historial)
        self.refrescar_historial()

    def mostrar_seleccion(self) -> None:
        seleccion = self.tabla.selection()
        if not seleccion:
            return
        ruta = Path(self.historial[int(seleccion[0])].get("ruta", ""))
        if ruta.is_file():
            subprocess.Popen(["explorer", "/select,", str(ruta)])
        elif ruta.parent.is_dir():
            self.estado.set("El archivo ya no está; abro su carpeta.")
            os.startfile(ruta.parent)
        else:
            self.estado.set(f"Ya no existe: {ruta}")

    def descargar(self, carpeta: Path = CARPETA_DESTINO) -> None:
        url = self.url.get().strip()
        if not self.ytdlp or "disabled" in self.boton.state():
            return
        if not url.startswith(("https://", "http://")):
            self.estado.set("El link debe empezar con https://")
            return
        try:
            carpeta.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            self.estado.set(f"No pude usar la carpeta: {error}")
            return
        self.boton.state(["disabled"])
        self.boton_en.state(["disabled"])
        self.progreso["value"] = 0
        self.estado.set("Iniciando…")
        comando = construir_comando(self.ytdlp, url, self.formato.get(), carpeta)
        threading.Thread(target=self.ejecutar, args=(comando,), daemon=True).start()

    def descargar_en(self) -> None:
        """Descarga una sola vez en otra carpeta; la de siempre no cambia."""
        if not self.url.get().strip().startswith(("https://", "http://")):
            self.estado.set("Primero pega un link que empiece con https://")
            return
        elegida = filedialog.askdirectory(
            parent=self, title="¿Dónde guardo esta descarga?", initialdir=CARPETA_DESTINO, mustexist=True
        )
        if elegida:
            self.descargar(Path(elegida))

    def ejecutar(self, comando: list[str]) -> None:
        ultimo_error = ""
        final = None
        try:
            proceso = subprocess.Popen(
                comando,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=SIN_CONSOLA,
            )
            for linea in proceso.stdout:
                linea = linea.strip()
                if match := PCT_RE.match(linea):
                    self.eventos.put(("progreso", float(match.group(1))))
                elif linea.startswith(FIN_PREFIJO):
                    ruta, _, duracion = linea[len(FIN_PREFIJO):].rpartition("|")
                    final = (ruta, duracion)
                elif linea.startswith("ERROR"):
                    ultimo_error = linea
                elif "[ExtractAudio]" in linea or "[Merger]" in linea:
                    self.eventos.put(("estado", "Convirtiendo…"))
            proceso.wait()
            if proceso.returncode == 0:
                carpeta = Path(final[0]).parent.name if final else "la carpeta"
                self.eventos.put(("fin", (f"Listo. Guardado en {carpeta}.", final)))
            else:
                self.eventos.put(("fin", (ultimo_error or f"Falló (código {proceso.returncode}).", None)))
        except OSError as error:
            self.eventos.put(("fin", (f"No pude ejecutar yt-dlp: {error}", None)))

    def procesar_eventos(self) -> None:
        while not self.eventos.empty():
            tipo, valor = self.eventos.get_nowait()
            if tipo == "progreso":
                self.progreso["value"] = valor
                self.estado.set(f"Descargando… {valor:.0f}%")
            elif tipo == "estado":
                self.estado.set(valor)
            elif tipo == "fin":
                mensaje, final = valor
                self.estado.set(mensaje)
                self.boton.state(["!disabled"])
                self.boton_en.state(["!disabled"])
                if mensaje.startswith("Listo"):
                    self.progreso["value"] = 100
                    self.url.set("")
                    if final:
                        self.agregar_historial(*final)
        self.after(100, self.procesar_eventos)

    def abrir_carpeta(self) -> None:
        CARPETA_DESTINO.mkdir(parents=True, exist_ok=True)
        os.startfile(CARPETA_DESTINO)


if __name__ == "__main__":
    # Que la barra de tareas muestre el ícono propio y no el de Python.
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("iamsirius.descargador-yt")
    except (AttributeError, OSError):
        pass
    App().mainloop()
