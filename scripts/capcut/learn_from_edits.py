#!/usr/bin/env python3
"""Aprende com a edição do usuário: compara o rascunho que a skill entregou com o que ele deixou no CapCut e sugere ajustes.

Cada vídeo comparado fica anotado em private/aprendizado.json. Sugestão vista em um vídeo só é "de olho"; em dois ou mais, "firme".
Nada muda sozinho: as sugestões que têm opção no config.json podem ser aplicadas com --apply, e as outras são para conversar.

Uso:
  learn_from_edits.py <pasta do rascunho> [--original arquivo.json] [--name VÍDEO]     compara, anota e mostra as sugestões
  learn_from_edits.py --show                                                          só as sugestões acumuladas
  learn_from_edits.py --apply 1,3                                                     grava estas no config.json da skill

O original é o draft_content.json do próprio rascunho, que o CapCut não regrava, ou o animacao/rascunho_original.json do vídeo.
"""

import argparse
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "common")]
import channel_config  # noqa: E402

# Microssegundos por segundo, a unidade do CapCut
MICROSECONDS = 1_000_000
# Onde as comparações ficam guardadas; não vai para o git
HISTORY = channel_config.SKILL_ROOT / "private" / "aprendizado.json"
# Vídeos em que a mesma mudança precisa aparecer para a sugestão ser firme
FIRM = 2
# Parte de um grupo (legendas, um som, animações) que precisa sumir para virar sugestão
REMOVED_SHARE = 0.5
# Clipes prontos de banco têm este começo no nome; eles têm velocidade própria e quase não podem repetir
STOCK_PREFIX = "banco_"
# Clipes que precisam mudar de velocidade para virar sugestão
MIN_CLIPS = 3
# Mudança mínima que conta: volume e velocidade em proporção, duração em segundos, tamanho em proporção
MIN_VOLUME, MIN_SPEED, MIN_SECONDS, MIN_SCALE = 0.1, 0.08, 0.5, 0.05


def summarize(draft, gain=1.0):
    """Números de um rascunho que mostram o gosto de quem editou.

    Args:
        draft (dict): JSON do rascunho.
        gain (float): Quanto o nivelamento do áudio subiu os sons; os volumes voltam à escala do config.json.

    Returns:
        dict: Medidas por assunto.
    """
    materials = {item["id"]: (kind, item) for kind, items in draft["materials"].items() if isinstance(items, list) for item in items if isinstance(item, dict) and "id" in item}
    groups, narration_end = defaultdict(list), 0
    for track in draft["tracks"]:
        for segment in track["segments"]:
            kind, material = materials.get(segment["material_id"], ("", {}))
            extras = [materials.get(reference, ("", {})) for reference in segment.get("extra_material_refs") or []]
            path = (material.get("path") or "").replace("\\", "/")
            piece = {
                "file": path.rsplit("/", 1)[-1], "start": segment["target_timerange"]["start"] / MICROSECONDS, "duration": segment["target_timerange"]["duration"] / MICROSECONDS,
                "speed": segment.get("speed") or 1.0, "volume": segment.get("volume", 1.0) / gain, "scale": ((segment.get("clip") or {}).get("scale") or {}).get("x", 1.0),
                "zoom": bool(segment.get("common_keyframes")), "transitions": [extra.get("name") for group, extra in extras if group == "transitions"],
            }
            groups[group_of(track, piece, any(group == "drafts" for group, _ in extras))].append(piece)
    voice = groups.get("voz", [])
    narration_end = max((piece["start"] + piece["duration"] for piece in voice), default=0)
    footage = groups.get("broll", [])
    stock = [piece for piece in footage if piece["file"].startswith(STOCK_PREFIX)]
    ending, music = groups.get("vinheta", []), groups.get("musica", [])
    return {
        "clipes": len(footage),
        "clipe_mediano": round(statistics.median([piece["duration"] for piece in footage]), 2) if footage else None,
        "velocidade": Counter(round(piece["speed"], 1) for piece in footage).most_common(1)[0][0] if footage else None,
        "velocidade_de_banco": round(statistics.median([piece["speed"] for piece in stock]), 1) if stock else None,
        "bancos": len(stock),
        "bancos_repetidos": len(stock) - len({piece["file"] for piece in stock}),
        "velocidades": {f"{piece['file']}@{piece['start']:.0f}": round(piece["speed"], 2) for piece in footage},
        "zooms": sum(piece["zoom"] for piece in footage + groups.get("animacao", [])),
        "transicoes": sorted({name for pieces in groups.values() for piece in pieces for name in piece["transitions"] if name}),
        "animacoes": len(groups.get("animacao", [])),
        "cortes_animados": dict(Counter(piece["file"].split("_")[1] for piece in groups.get("transicao", []))),
        "legendas": len(groups.get("legenda", [])),
        "avatar": round(sum(piece["duration"] for piece in groups.get("avatar", [])), 1),
        "avatar_escala": round(statistics.median([piece["scale"] for piece in groups["avatar"]]), 3) if groups.get("avatar") else None,
        "musica_volume": round(statistics.median([piece["volume"] for piece in music]), 3) if music else None,
        "vinheta_antecedencia": round(narration_end - ending[0]["start"], 1) if ending else None,
        "vinheta_velocidade": round(ending[0]["speed"], 2) if ending else None,
        "sons": {name: {"vezes": count, "volume": round(statistics.median([piece["volume"] for piece in groups["som"] if piece["file"] == name]), 3)} for name, count in sorted(Counter(piece["file"] for piece in groups.get("som", [])).items())},
    }


def group_of(track, piece, compound):
    """Papel de um segmento no vídeo. Vale o arquivo antes da trilha, porque o usuário muda coisas de trilha.

    Args:
        track (dict): A trilha.
        piece (dict): O segmento resumido.
        compound (bool): True se é uma composição do CapCut.

    Returns:
        str: O papel.
    """
    name, file = track.get("name") or "", piece["file"]
    if track["type"] == "text":
        return "legenda"
    if track["type"] == "audio":
        if file.startswith("sfx_"):
            return "som"
        if name == "music":
            return "musica"
        return "voz" if "narration" in file or name == "narration" else "outro_som"
    if compound:
        return "vinheta"
    if file.startswith("avatar"):
        return "avatar"
    if file.startswith("transicao_"):
        return "transicao"
    if name == "filler" or "fundo_preenchimento" in file or "background" in file:
        return "fundo"
    if file.endswith(".mov"):
        return "animacao"
    return "broll" if not file.startswith("promo") else "propaganda"


def suggestions(before, after):
    """O que a edição sugere mudar.

    Args:
        before (dict): Medidas do original.
        after (dict): Medidas do editado.

    Returns:
        list: Dicionários com id, texto, opção do config.json (ou None) e valor.
    """
    found = []

    def add(identifier, text, option=None, value=None):
        """Anota uma sugestão.

        Args:
            identifier (str): Nome fixo, para somar entre vídeos.
            text (str): O que foi visto.
            option (Optional[str]): Opção do config.json.
            value (Any): Valor sugerido.
        """
        found.append({"id": identifier, "text": text, "option": option, "value": value})

    def changed(name, least):
        """True se uma medida existe dos dois lados e mudou mais que o mínimo.

        Args:
            name (str): A medida.
            least (float): Mudança mínima, em proporção.

        Returns:
            bool: True se mudou.
        """
        return bool(before[name] and after[name]) and abs(after[name] / before[name] - 1) >= least

    if before["legendas"] and after["legendas"] < before["legendas"] * (1 - REMOVED_SHARE):
        add("legendas", f"tirou {before['legendas'] - after['legendas']} de {before['legendas']} legendas", "montagem.legendas.usar", False)
    if changed("velocidade", MIN_SPEED):
        add("velocidade", f"B-roll de {before['velocidade']:g}x para {after['velocidade']:g}x", "broll.velocidade", after["velocidade"])
    if changed("velocidade_de_banco", MIN_SPEED):
        add("velocidade_de_banco", f"clipes de banco de {before['velocidade_de_banco']:g}x para {after['velocidade_de_banco']:g}x", "broll.velocidade_de_banco", after["velocidade_de_banco"])
    slowed = [name for name, speed in before["velocidades"].items() if after["velocidades"].get(name, speed) < speed * (1 - MIN_SPEED)]
    # Se a velocidade geral já mudou, a lista clipe a clipe só repetiria
    if len(slowed) >= MIN_CLIPS and "velocidade" not in {item["id"] for item in found}:
        add("clipes_mais_lentos", f"deixou {len(slowed)} clipes mais lentos: {', '.join(name.split(' - ')[0].split('@')[0] + ' ' + name.rsplit('@', 1)[1] + 's' for name in slowed)}")
    if after["bancos_repetidos"] < before["bancos_repetidos"]:
        add("bancos_repetidos", f"tirou {before['bancos_repetidos'] - after['bancos_repetidos']} de {before['bancos_repetidos']} repetições de clipe de banco")
    if before["bancos"] and after["bancos"] < before["bancos"] * (1 - REMOVED_SHARE / 2):
        add("bancos", f"clipes de banco de {before['bancos']} para {after['bancos']}")
    if before["clipes"] and after["clipes"] and abs(after["clipe_mediano"] - before["clipe_mediano"]) >= MIN_SECONDS and abs(after["clipes"] / before["clipes"] - 1) >= 0.1:
        add("ritmo", f"clipe típico de {before['clipe_mediano']:g}s para {after['clipe_mediano']:g}s ({before['clipes']} clipes viraram {after['clipes']})")
    if changed("musica_volume", MIN_VOLUME):
        add("musica_volume", f"música de {before['musica_volume']:g} para {after['musica_volume']:g}", "montagem.musica.volume", min(1, after["musica_volume"]))
    if before["musica_volume"] and not after["musica_volume"]:
        add("musica_fora", "tirou a música", "montagem.musica.usar", False)
    if before["vinheta_antecedencia"] and after["vinheta_antecedencia"] is None:
        add("vinheta_fora", "tirou a vinheta final", "montagem.vinheta_final.usar", False)
    elif before["vinheta_antecedencia"] and abs(after["vinheta_antecedencia"] - before["vinheta_antecedencia"]) >= MIN_SECONDS:
        add("vinheta_antes", f"vinheta começa {after['vinheta_antecedencia']:g}s antes do fim (era {before['vinheta_antecedencia']:g}s)", "montagem.vinheta_final.antecedencia", after["vinheta_antecedencia"])
    if changed("vinheta_velocidade", MIN_SPEED):
        add("vinheta_velocidade", f"vinheta final a {after['vinheta_velocidade']:g}x (era {before['vinheta_velocidade']:g}x)")
    if before["avatar"] and after["avatar"] < before["avatar"] * (1 - REMOVED_SHARE):
        add("avatar_fora", "tirou o avatar da maior parte do vídeo", "visual.avatar.mostrar", False)
    if changed("avatar_escala", MIN_SCALE):
        add("avatar_escala", f"avatar {after['avatar_escala'] / before['avatar_escala']:.2f}x o tamanho que tinha")
    if before["animacoes"] and after["animacoes"] < before["animacoes"] * (1 - REMOVED_SHARE / 2):
        add("animacoes", f"tirou {before['animacoes'] - after['animacoes']} de {before['animacoes']} animações")
    if after["zooms"] > before["zooms"] + 2:
        add("zooms", f"pôs movimento em {after['zooms'] - before['zooms']} pedaços")
    for name in sorted(set(after["transicoes"]) - set(before["transicoes"])):
        add(f"transicao:{name}", f"usou a transição «{name}»")
    for name, count in before["cortes_animados"].items():
        now = after["cortes_animados"].get(name, 0)
        if now < count * (1 - REMOVED_SHARE):
            add(f"corte_seco:{name}", f"tirou {count - now} de {count} transições «{name}»")
    for name, sound in before["sons"].items():
        now = after["sons"].get(name, {"vezes": 0})
        if now["vezes"] < sound["vezes"] * (1 - REMOVED_SHARE):
            add(f"som_fora:{name}", f"tirou {sound['vezes'] - now['vezes']} de {sound['vezes']} usos do som {name}")
        elif abs(now["volume"] / sound["volume"] - 1) >= MIN_VOLUME:
            add(f"som_volume:{name}", f"som {name} de {sound['volume']:g} para {now['volume']:g}")
    return found


def gather(history):
    """Junta as sugestões de todos os vídeos.

    Args:
        history (dict): Sugestões por vídeo, do mais antigo ao mais novo.

    Returns:
        list: Sugestões, das mais repetidas para as menos; o texto e o valor são os do vídeo mais recente.
    """
    merged = {}
    for video, items in history.items():
        for item in items:
            entry = merged.setdefault(item["id"], {"videos": []})
            entry.update({key: value for key, value in item.items()}, videos=[*entry["videos"], video])
    return sorted(merged.values(), key=lambda item: (-len(item["videos"]), item["id"]))


def current_value(config, option):
    """Valor de uma opção do config.json.

    Args:
        config (dict): Configuração.
        option (str): Caminho com pontos.

    Returns:
        Any: O valor.
    """
    for part in option.split("."):
        config = config[part]
    return config


def report(items, config):
    """Linhas para mostrar.

    Args:
        items (list): Sugestões juntadas.
        config (dict): Configuração atual.

    Returns:
        list: As linhas.
    """
    lines = []
    for number, item in enumerate(items, start=1):
        strength = "firme" if len(item["videos"]) >= FIRM else "de olho"
        if item["option"] is None:
            target = "não é opção do config.json"
        elif current_value(config, item["option"]) == item["value"]:
            target = f"{item['option']} já está em {json.dumps(item['value'])}"
        else:
            target = f"{item['option']}: {json.dumps(current_value(config, item['option']))} -> {json.dumps(item['value'])}"
        lines.append(f"{number:2d}. [{strength}, {len(item['videos'])} vídeo(s)] {item['text']} · {target}")
    return lines or ["nenhuma sugestão: o que saiu da skill ficou como estava"]


def apply(items, numbers, path):
    """Grava sugestões no config.json, sem perder os comentários dele.

    Args:
        items (list): Sugestões juntadas.
        numbers (list): Números escolhidos, a partir de 1.
        path (Path): O config.json.

    Returns:
        list: Opções gravadas.
    """
    values, written = json.loads(path.read_text(encoding="utf8")), []
    original = path.read_text(encoding="utf8")
    for number in numbers:
        item = items[number - 1] if 1 <= number <= len(items) else None
        if item is None or item["option"] is None:
            raise channel_config.ConfigError(f"a sugestão {number} não existe ou não é uma opção do config.json")
        *groups, name = item["option"].split(".")
        level = values
        for group in groups:
            level = level.setdefault(group, {})
        level[name] = item["value"]
        written.append(item["option"])
    path.write_text(json.dumps(values, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    try:
        channel_config.load(path.parent)
    except channel_config.ConfigError:
        path.write_text(original, encoding="utf8")
        raise
    return written


def main(arguments=None):
    """Compara, mostra ou aplica.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.

    Returns:
        int: 1 se não deu para fazer.
    """
    parser = argparse.ArgumentParser(description="Sugestões a partir da edição feita no CapCut")
    parser.add_argument("draft", type=Path, nargs="?")
    parser.add_argument("--original", type=Path)
    parser.add_argument("--name")
    parser.add_argument("--show", action="store_true")
    parser.add_argument("--apply")
    parser.add_argument("--history", type=Path, default=HISTORY)
    parser.add_argument("--config", type=Path, default=channel_config.SKILL_ROOT / channel_config.FILE_NAME)
    options = parser.parse_args(arguments)
    history = json.loads(options.history.read_text(encoding="utf8")) if options.history.exists() else {}
    try:
        if options.draft:
            original = options.original or options.draft / "draft_content.json"
            edited = options.draft / "draft_info.json"
            if not original.exists() or not edited.exists():
                print(f"!! falta {original if not original.exists() else edited}")
                return 1
            drafts = [json.loads(path.read_text(encoding="utf8")) for path in (original, edited)]
            # O CapCut descarta o campo ao gravar: vale o do rascunho como saiu daqui
            before, after = (summarize(draft, drafts[0].get("ganho_audio", 1.0)) for draft in drafts)
            history[options.name or options.draft.name] = suggestions(before, after)
            options.history.parent.mkdir(parents=True, exist_ok=True)
            options.history.write_text(json.dumps(history, ensure_ascii=False, indent=1), encoding="utf8")
        items = gather(history)
        if options.apply:
            print("gravado no config.json:", ", ".join(apply(items, [int(number) for number in options.apply.split(",")], options.config)))
            return 0
        print("\n".join(report(items, channel_config.load(options.config.parent))))
    except channel_config.ConfigError as error:
        print(f"!! {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
