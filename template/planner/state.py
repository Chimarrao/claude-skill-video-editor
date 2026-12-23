"""Opções do vídeo, lidas do plan_data.py, e o que se acumula enquanto as cenas são montadas."""

import os
from dataclasses import dataclass, field

# Tempo, em segundos, que a cena leva para sair antes de a próxima entrar
EXIT_TIME = 0.3
# Tempo ocupado pelo menu na troca de item: as peças só entram depois
MENU_DURATION = 3.7
# A legenda do B-roll espera a animação anterior sair, para não parecer que pisca
LABEL_DELAY = 1.8
# O último item de cada cena fica pelo menos isto na tela
MIN_DWELL = 1.8
# Espaço mínimo entre peças quando uma entrada precisa ser antecipada
MIN_INTERVAL = 0.4
# Tipos de vídeo em que animação e B-roll ocupam janelas separadas
WEBDOC_KINDS = ("webdoc_broll", "webdoc_rounds")


@dataclass
class Settings:
    """Opções do plan_data.py; cada campo tem o nome da constante em minúsculas."""

    video_kind: str = ""
    coverage: tuple = (88, 92)  # % mínima e máxima do vídeo com animação ou título
    title_style: str = "monokai"  # monokai (terminal) ou report (webdoc sério)
    max_titles: float = 5  # % máxima do vídeo com título de impacto
    title_min_start: float = 30  # nenhum título antes deste segundo
    menu: list = field(default_factory=list)  # [(nome, arquivo, cor)]
    menu_title: str = "ITEMS"
    menu_style: str = "explorer"
    menu_details: list = field(default_factory=list)
    menu_extensions: bool = False  # mostra a extensão: só quando a lista é de arquivos
    hud_item: bool = False  # contador do item no canto
    titlecard_logo_required: bool = False
    pieces_require_logo: bool = False
    minimum_overlay: bool = False  # lista só com menu, cartela e B-roll
    logos_with_plate: list = field(default_factory=list)  # logos que somem no fundo escuro
    item_gap: float = 0.9  # segundos mínimos entre dois itens de um grafo
    graph_scale: float = None  # ampliação máxima dos grafos; o padrão depende do tipo
    anim_max: float = 0.35  # fração máxima dos itens sem B-roll
    clip_lead: float = 0.4  # as peças somem isto antes de um clipe
    clip_margin: float = 0.15  # e voltam isto depois dele
    broll: list = field(default_factory=list)  # [(cena, arquivo, entrada, saída, velocidade, início)]
    broll_preview: bool = True
    max_clips_per_item: int = None
    allowed_empties: list = field(default_factory=list)
    promo_after: object = None  # Phrase da cena que retoma depois da propaganda
    final_before_end: float = 6.9  # segundos finais cobertos pela vinheta

    def __post_init__(self):
        """Completa os padrões que dependem do tipo de vídeo."""
        if self.graph_scale is None:
            self.graph_scale = 2.6 if self.rounds else 1.5
        if self.max_clips_per_item is None:
            self.max_clips_per_item = 6 if self.webdoc else 2

    @property
    def rounds(self):
        """Comparativo em rounds?

        Returns:
            bool: True se é.
        """
        return self.video_kind == "webdoc_rounds"

    @property
    def webdoc(self):
        """Webdoc com B-roll (rounds é um deles)?

        Returns:
            bool: True se é.
        """
        return self.video_kind in WEBDOC_KINDS

    def load(self, module):
        """Lê as opções de um módulo plan_data, no próprio objeto.

        Args:
            module (module): Módulo plan_data.
        """
        values = {name: getattr(module, name.upper()) for name in self.__dataclass_fields__ if hasattr(module, name.upper())}
        self.__init__(**values)


@dataclass
class PlanState:
    """O que as cenas vão deixando para as conferências e para os arquivos finais. Tempos em segundos."""

    warnings: list = field(default_factory=list)  # reprovam o plano, a não ser com STRICT=0
    footage_warnings: list = field(default_factory=list)  # peças movidas ou descartadas por causa de um clipe
    tips: list = field(default_factory=list)
    life: dict = field(default_factory=dict)  # cena -> [(de, até)] com algo na tela
    piece_life: dict = field(default_factory=dict)  # cena -> [(entra, some)] das peças
    clip_windows: dict = field(default_factory=dict)  # cena -> [(início, fim)] dos clipes
    pause_windows: dict = field(default_factory=dict)  # lista curta -> pausas em que o vídeo pode rodar
    overlay_light: list = field(default_factory=list)  # [início, fim] dos rótulos sobre B-roll
    titles: list = field(default_factory=list)  # (início, duração) dos títulos sobre outras peças
    quiet_scenes: set = field(default_factory=set)  # cenas em que ficar parado é normal
    promo: tuple = (None, None)  # (a fala para, a fala retoma)

    def warn(self, scene, message):
        """Anota um problema de uma cena.

        Args:
            scene (str): Identificador da cena.
            message (str): Texto mostrado ao usuário.
        """
        self.warnings.append(f"[{scene}] {message}")


settings = Settings()
state = PlanState()


def strict():
    """Problemas reprovam o plano? (STRICT=0 desliga)

    Returns:
        bool: True se reprovam.
    """
    return os.environ.get("STRICT", "1") == "1"
