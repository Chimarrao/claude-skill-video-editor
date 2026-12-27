"""Keyframes de escala no formato do CapCut: o zoom fica no projeto, e o usuário muda ou apaga no próprio editor."""

from draft_format import new_id

# Tipo de keyframe da escala; com a proporção travada, vale para os dois eixos
SCALE_PROPERTY = "KFTypeScaleX"


def point(offset, value):
    """Um keyframe, em linha reta até o seguinte.

    Args:
        offset (int): Instante desde o começo do segmento, em microssegundos.
        value (float): Escala.

    Returns:
        dict: O keyframe.
    """
    return {
        "curveType": "Line", "graphID": "", "id": new_id(), "left_control": {"x": 0.0, "y": 0.0}, "right_control": {"x": 0.0, "y": 0.0},
        "time_offset": int(offset), "values": [float(value)],
    }


def add_zoom(segment, amount):
    """Faz o segmento crescer devagar, do começo ao fim. Não mexe em segmento que já tem keyframe.

    Args:
        segment (dict): Segmento do rascunho; é alterado.
        amount (float): Quanto cresce: 0.05 é 5%.

    Returns:
        bool: True se o zoom entrou.
    """
    if segment.get("common_keyframes"):
        return False
    scale = segment.setdefault("clip", {}).setdefault("scale", {"x": 1.0, "y": 1.0})
    start, duration = scale["x"], segment["target_timerange"]["duration"]
    points = [point(0, start), point(duration, round(start * (1 + amount), 5))]
    segment["uniform_scale"] = {"on": True, "value": 1.0}
    segment["common_keyframes"] = [{"id": new_id(), "keyframe_list": points, "material_id": "", "property_type": SCALE_PROPERTY}]
    return True
