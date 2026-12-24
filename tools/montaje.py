#!/usr/bin/env python3
"""Arma el video de portada de v2.html con las grabaciones de casos/ y, si existen,
las tomas reales de portada/tomas/01.mp4 .. 04.mp4 (cada una entra antes de su escena).

Uso: python3 tools/montaje.py          (requiere ffmpeg)
Salida: portada/portada-{pc,movil}.{mp4,jpg} y portada/montaje.json
"""
import json
import pathlib
import subprocess
import tempfile

RAIZ = pathlib.Path(__file__).resolve().parent.parent
CASOS, SALIDA = RAIZ / "casos", RAIZ / "portada"
FONDO, FPS, TOMA_SEG = "0x123845", 30, 3.5

# (texto, segundos, clips_pc, clips_movil); en movil, x = recorte horizontal de la pantalla ancha
ESCENAS = [
    ("El cliente pide desde su celular", 6.0, ["flujo-1-pide", "flujo-2-calcula"], [("flujo-1-pide", None)]),
    ("El pedido aparece en tu panel", 4.3, ["flujo-3-avisa"], [("flujo-3-avisa", 360)]),
    ("Se pesa, se cobra y baja el stock", 6.0, ["flujo-4-cobra"], [("flujo-4-cobra", 300)]),
    ("Y el cliente vuelve con un amigo", 4.5, ["flujo-5-crece"], [("flujo-5-crece", 230)]),
]


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def codificar(entradas, filtro, seg, destino, crf=23):
    ffmpeg(*entradas, "-filter_complex", filtro, "-map", "[v]", "-t", seg, "-an", "-r", FPS,
           "-c:v", "libx264", "-preset", "slow", "-crf", crf, "-pix_fmt", "yuv420p", destino)


def escena(clips, seg, ancho, alto, destino):
    """clips: lista de (nombre, recorte_x). Los compone centrados sobre el fondo de marca."""
    entradas, filtros = [], [f"color=c={FONDO}:s={ancho}x{alto}:r={FPS}:d={seg}[b0]"]
    for i, (nombre, x) in enumerate(clips):
        entradas += ["-i", CASOS / f"{nombre}.mp4"]
        recorte = f"crop=800:720:{x}:0," if x is not None else ""
        filtros.append(
            f"[{i}:v]{recorte}scale={ancho // len(clips) - 40}:{alto - 40}:force_original_aspect_ratio=decrease:"
            f"force_divisible_by=2,setsar=1,tpad=stop_mode=clone:stop_duration={seg}[c{i}]"
        )
        hueco = ancho / len(clips)
        filtros.append(f"[b{i}][c{i}]overlay=x={hueco * i + hueco / 2}-w/2:y=(H-h)/2[b{i + 1}]")
    filtros.append(f"[b{len(clips)}]null[v]")
    codificar(entradas, ";".join(filtros), seg, destino)


def toma(origen, ancho, alto, destino):
    filtro = f"[0:v]scale={ancho}:{alto}:force_original_aspect_ratio=increase,crop={ancho}:{alto},setsar=1[v]"
    codificar(["-i", origen], filtro, TOMA_SEG, destino)


def duracion(ruta):
    return float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(ruta)]))


def main():
    SALIDA.mkdir(exist_ok=True)
    marcas = {}
    for formato, (ancho, alto) in {"pc": (1280, 720), "movil": (720, 900)}.items():
        with tempfile.TemporaryDirectory() as tmp:
            tmp, partes, lista, t = pathlib.Path(tmp), [], [], 0.0
            for n, (texto, seg, pc, movil) in enumerate(ESCENAS, 1):
                real = SALIDA / "tomas" / f"{n:02d}.mp4"
                inicio = t
                if real.exists():
                    partes.append(tmp / f"{n}a.mp4")
                    toma(real, ancho, alto, partes[-1])
                    t += duracion(partes[-1])
                partes.append(tmp / f"{n}b.mp4")
                clips = [(c, None) for c in pc] if formato == "pc" else movil
                escena(clips, seg, ancho, alto, partes[-1])
                t += duracion(partes[-1])
                lista.append({"t": round(inicio, 2), "texto": texto})
            (tmp / "lista.txt").write_text("".join(f"file '{p}'\n" for p in partes))
            video = SALIDA / f"portada-{formato}.mp4"
            ffmpeg("-f", "concat", "-safe", "0", "-i", tmp / "lista.txt", "-c", "copy", "-movflags", "+faststart", video)
            ffmpeg("-ss", "2", "-i", video, "-frames:v", "1", "-q:v", "4", SALIDA / f"portada-{formato}.jpg")
            marcas[formato] = lista
            print(f"{video.name}: {duracion(video):.1f} s, {video.stat().st_size / 1e6:.2f} MB")
    (SALIDA / "montaje.json").write_text(json.dumps(marcas, ensure_ascii=False))


if __name__ == "__main__":
    main()
