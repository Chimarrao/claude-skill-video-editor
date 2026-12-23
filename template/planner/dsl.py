"""O que se escreve no plan_data.py: peças, que aparecem dentro de uma cena, e cenas.

`at` diz quando a peça entra: None (junto da anterior), "palavra" (a próxima vez que for falada), ("palavra", segundo aproximado),
ou At("palavra", "frase"). Imagem é o nome em src/images, "ic:nome[:cor]" para ícone de linha, ou "asset:arquivo" da pasta Assets.
Os limites de tamanho dos textos são os que cabem no desenho de cada peça.
"""

from PIL import Image

from planner.images import bring_asset, bring_page, project_image, rounded_aspect
from planner.state import settings, state

# Cores dos lados de um comparativo: A quente, B frio
COR_A, COR_B = "#ff7b3a", "#3fa3ff"
# Caracteres que cabem na coluna de rótulos das barras
BARS_LABEL_MAX = 11
# Borda direita da janela do navegador sem invadir o avatar
MAX_PAGE_WIDTH = 1440


def limit(condition, message):
    """Recusa a peça quando ela não cabe no desenho.

    Args:
        condition (bool): Condição que precisa ser verdadeira.
        message (str): Texto mostrado ao usuário.
    """
    if not condition:
        raise SystemExit(message)


def piece(slot, kind, at, **props):
    """Peça genérica: `slot` é a região da tela.

    Args:
        slot (str): Região da tela.
        kind (str): Tipo.
        at (Union[str, tuple, float]): Quando a peça entra: a palavra falada, (palavra, segundo aproximado) ou o segundo.
        **props (Any): Dados da peça.

    Returns:
        dict: A peça.
    """
    return {"slot": slot, "kind": kind, "at": at, "props": props}


# ---------- itens de grafo ----------
def Item(img, label=None, at=None, id=None, parent=None, parents=None, h=240, plate=False, circular=False, over=None, dx=0, dy=0, highlight=False, target=None, color=None, bezel=None, mono=False):
    """Item de um grafo.

    Args:
        img (str): Nome da imagem, ou "ic:nome" para um ícone de linha.
        label (str): Rótulo mostrado na tela.
        at (Union[str, tuple, float]): Quando a peça entra: a palavra falada, (palavra, segundo aproximado) ou o segundo.
        id (str): Identificador da cena ou do item.
        parent (Optional[str]): Item que manda a seta para este.
        parents (Optional[list]): Vários itens que mandam seta para este.
        h (Optional[int]): Altura, em pixels, antes da ampliação.
        plate (bool): Põe o cartão branco.
        circular (bool): Recorta em círculo, para foto.
        over (Optional[str]): Item sobre o qual este fica.
        dx (float): Deslocamento horizontal, em pixels.
        dy (float): Deslocamento vertical, em pixels.
        highlight (bool): Destaca o item.
        target (Optional[int]): Posição do item que recebe o destaque no lugar deste.
        color (str): Cor do ícone de linha.
        bezel (Optional[bool]): False tira o disco do ícone de linha.
        mono (bool): Usa a logo em cinza.

    Returns:
        dict: O item.
    """
    return {
        "img": bring_asset(img), "label": label, "at": at, "id": id, "parents": [parent] if parent else parents or [], "h": h, "plate": plate,
        "circular": circular, "over": over, "dx": dx, "dy": dy, "highlight": highlight, "target": target, "color": color, "bezel_forced": bezel, "mono": mono,
    }


# ---------- peças da lista e do webdoc ----------
def Logo(logo, name, year, color, acronym=None, at=None):
    """Logo com nome e ano, ou a sigla quando não há logo oficial.

    Args:
        logo (Optional[str]): Nome da imagem da logo.
        name (str): Nome.
        year (str): Ano.
        color (str): Cor.
        acronym (Optional[str]): Sigla usada quando não há logo.
        at (Union[str, tuple, float]): Quando a peça entra: a palavra falada, (palavra, segundo aproximado) ou o segundo.

    Returns:
        dict: A peça.
    """
    return piece("logo", "logo", at, logo=logo, name=name, year=year, color=color, acronym=acronym)


def FreeLogo(logo, at=None, h=250, plate=None):
    """Logo grande à esquerda, sem cartão se for transparente. Use a logo do assunto da animação ao lado.

    Args:
        logo (Optional[str]): Nome da imagem da logo.
        at (Union[str, tuple, float]): Quando a peça entra: a palavra falada, (palavra, segundo aproximado) ou o segundo.
        h (int): Altura, em pixels.
        plate (Optional[bool]): Força ou dispensa o cartão branco.

    Returns:
        dict: A peça.
    """
    return piece("left", "freelogo", at, logo=logo, h=h, plate_forced=plate)


def People(people, at=None, group=False):
    """Pessoas: [(foto ou None, nome, papel)].

    Args:
        people (list): Pessoas, como (foto ou None, nome, papel).
        at (Union[str, tuple, float]): Quando a peça entra: a palavra falada, (palavra, segundo aproximado) ou o segundo.
        group (str): Nome do grupo.

    Returns:
        dict: A peça.
    """
    return piece("people", "people", at, people=[{"photo": photo, "name": name, "role": role} for photo, name, role in people], group=group)


def Code(id, at=None):
    """Janela de código com o trecho `id` de codes_source.json.

    Args:
        id (str): Trecho de codes_source.json.
        at (Union[str, tuple, float]): Quando a peça entra: a palavra falada, (palavra, segundo aproximado) ou o segundo.

    Returns:
        dict: A peça.
    """
    return piece("dir", "code", at, id=id)


def Stat(value, label, color="#a6e22e", pct=None, at=None, logo=None):
    """Número grande com rótulo.

    Args:
        value (str): O número.
        label (str): Rótulo mostrado na tela.
        color (str): Cor.
        pct (Optional[float]): Porcentagem do anel, de 0 a 100.
        at (Union[str, tuple, float]): Quando a peça entra: a palavra falada, (palavra, segundo aproximado) ou o segundo.
        logo (Optional[str]): Nome da imagem da logo.

    Returns:
        dict: A peça.
    """
    limit(len(str(value)) <= 9 and len(label) <= 38, f"Stat '{value}' / '{label}': valor <= 9 caracteres e rotulo <= 38 (menos texto, mais imagem)")
    return {**piece("dir", "stat", at, value=value, label=label, color=color, pct=pct), "logo": logo}


def Facts(lines, at=None, logo=None):
    """Até 3 linhas com ícone: [("ic:nome", "texto curto"[, cor])].

    Args:
        lines (list): Linhas de texto.
        at (Union[str, tuple, float]): Quando a peça entra: a palavra falada, (palavra, segundo aproximado) ou o segundo.
        logo (Optional[str]): Nome da imagem da logo.

    Returns:
        dict: A peça.
    """
    limit(len(lines) <= 3 and all(len(line[1]) <= 34 for line in lines), f"Fatos {lines}: no maximo 3 linhas de ate 34 caracteres (muito texto)")
    rows = [{"icon": line[0], "text": line[1], **({"color": line[2]} if len(line) > 2 else {})} for line in lines]
    return {**piece("dir", "facts", at, lines=rows), "logo": logo}


def Graph(items, dir="LR", links=(), at=None):
    """Grafo dentro de um item ou bloco. `dir`: LR (esquerda para direita) ou TB (cima para baixo).

    Args:
        items (list): Itens do grafo.
        dir (str): LR, da esquerda para a direita, ou TB, de cima para baixo.
        links (list): Ligações extras entre itens, como pares de identificadores.
        at (Union[str, tuple, float]): Quando a peça entra: a palavra falada, (palavra, segundo aproximado) ou o segundo.

    Returns:
        dict: A peça.
    """
    for item in items:
        limit(len(item.get("label") or "") <= 26, f"Grafo: rotulo '{item.get('label')}' > 26 caracteres (sobrepoe o vizinho); encurte")
    return piece("dir", "graph", at, items=items, dir=dir, links=list(links))


def Comparison(columns, lines, at=None):
    """Tabela. columns: [(logo ou None, "nome", cor)]; lines: [("critério", (valores...), índice do vencedor ou None)].

    Args:
        columns (list): Colunas, como (logo ou None, nome, cor).
        lines (list): Linhas, como (critério, valores, vencedor ou None).
        at (Union[str, tuple, float]): Quando a peça entra: a palavra falada, (palavra, segundo aproximado) ou o segundo.

    Returns:
        dict: A peça.
    """
    heads = [{"logo": logo, "label": label, "color": color} for logo, label, color in columns]
    return piece("dir", "comparison", at, columns=heads, lines=[{"label": label, "values": list(values), "wins": winner} for label, values, winner in lines])


def Screenshot(img, caption, width=900, at=None):
    """Tela ou foto parada, com moldura e legenda; nunca esticada além do arquivo.

    Args:
        img (str): Nome da imagem.
        caption (str): Legenda.
        width (int): Largura, em pixels.
        at (Union[str, tuple, float]): Quando a peça entra: a palavra falada, (palavra, segundo aproximado) ou o segundo.

    Returns:
        dict: A peça.
    """
    img = bring_asset(img)
    path = project_image(img, ("png", "jpg", "webp"))
    if path:
        width = min(width, Image.open(path).size[0])
    limit(len(caption) <= 60, f"Tela '{img}': legenda > 60 caracteres (curta!)")
    if img.startswith("tela_"):
        print(f"AVISO B-ROLL-PRIMEIRO: Screenshot('{img}') é uma tela de interface parada; se um vídeo de Assets/ mostra isso, use BrollWindow (o usuário troca por vídeo à mão)")
    return piece("dir", "screen", at, img=img, caption=caption, width=width)


def WebPage(img, url=None, y=0, mark=None, at=None, width=1400):
    """Janela de navegador com a captura real de uma página, rolando.

    A captura e o .json ao lado dela são feitos por scripts/web/capture_page.mjs; com --find, ela guarda a posição dos textos.
    Várias seguidas com a mesma imagem rolam a mesma janela.

    Args:
        img (str): Captura, no formato asset:arquivo.png.
        url (str): Endereço mostrado na barra.
        y (Union[int, str]): Rolagem, em pixels da página, ou um texto achado com --find.
        mark (Union[tuple, str, None]): Destaque amarelo: (x, y, largura, altura), ou um texto achado com --find.
        at (Union[str, tuple, float]): Quando a peça entra: a palavra falada, (palavra, segundo aproximado) ou o segundo.
        width (int): Largura, em pixels.

    Returns:
        dict: A peça.
    """
    limit(width <= MAX_PAGE_WIDTH, f"WebPage: width <= {MAX_PAGE_WIDTH} (a janela invadiria a zona do avatar)")
    name, image_width, image_height, capture = bring_page(img)

    def located(value, purpose):
        """Troca um texto da página pelo retângulo dele.

        Args:
            value (Any): Texto ou retângulo.
            purpose (str): Uso citado na mensagem de erro.

        Returns:
            Any: O retângulo, ou o próprio valor.
        """
        if not isinstance(value, str):
            return value
        rectangle = (capture.get("marks") or {}).get(value)
        limit(rectangle, f"WebPage '{img}': texto '{value}' ({purpose}) não está no .json (use --find '{value}' ao capturar)")
        return rectangle

    highlight = located(mark, "mark")
    if isinstance(highlight, (tuple, list)):
        highlight = dict(zip("xywh", highlight))
    if isinstance(y, str):
        y = max(0, located(y, "y")["y"] - 220)
    if highlight:
        limit(highlight["y"] <= capture["css_height"], f"WebPage '{img}': mark fora da captura (y={highlight['y']} > {capture['css_height']})")
    address = url or capture.get("final_url") or capture["url"]
    return piece("center", "webpage", at, img=name, url=address, iw=image_width, ih=image_height, cssW=capture["css_width"], y=int(y), mark=highlight, width=width)


def VideoThumb(img, title, channel="", meta="", duration="", heading="", at=None):
    """Miniatura de um vídeo citado na fala, no estilo de um cartão do YouTube.

    Args:
        img (str): Nome da imagem.
        title (str): Título.
        channel (str): Canal.
        meta (str): Visualizações e data.
        duration (str): Duração mostrada no canto.
        heading (str): Título acima do cartão.
        at (Union[str, tuple, float]): Quando a peça entra: a palavra falada, (palavra, segundo aproximado) ou o segundo.

    Returns:
        dict: A peça.
    """
    limit(len(title) <= 70 and len(channel) <= 40 and len(heading) <= 30, "VideoThumb: title ≤ 70, channel ≤ 40, heading ≤ 30 caracteres")
    img = bring_asset(img)
    return piece("center", "videothumb", at, img=img, title=title, channel=channel, meta=meta, duration=duration, heading=heading, asp=rounded_aspect(img))


def Gallery(items, title="", at=None):
    """De 2 a 5 imagens iguais com legenda: [(imagem, legenda[, cor])]. Use no lugar de listas de ícones.

    Args:
        items (list): Imagens, como (imagem, legenda e, se quiser, cor).
        title (str): Título.
        at (Union[str, tuple, float]): Quando a peça entra: a palavra falada, (palavra, segundo aproximado) ou o segundo.

    Returns:
        dict: A peça.
    """
    limit(2 <= len(items) <= 5, "Gallery: 2 a 5 imagens")
    cells = []
    for image, caption, *color in items:
        limit(len(caption) <= 28, f"Gallery: legenda '{caption}' > 28 caracteres")
        cells.append({"img": image, "caption": caption, "asp": rounded_aspect(image), "color": color[0] if color else None, "contain": str(image).startswith("logo_")})
    return piece("center", "gallery", at, title=title, items=cells)


def Title(lines, dur=3.2, tag="", at=None):
    """Título de impacto sobre as outras peças, que some sozinho.

    Args:
        lines (list): Linhas de texto.
        dur (float): Tempo na tela, em segundos.
        tag (str): Etiqueta curta.
        at (Union[str, tuple, float]): Quando a peça entra: a palavra falada, (palavra, segundo aproximado) ou o segundo.

    Returns:
        dict: A peça.
    """
    return piece("overlay", "title", at, lines=lines, tag=tag, dur=dur)


def Center(piece):
    """Move uma peça para o centro da tela, num Block.

    Args:
        piece (dict): Peça da animação.

    Returns:
        dict: A peça.
    """
    return {**piece, "slot": "center"}


# ---------- comparativo em rounds ----------
def Side(name, logo=None, color=COR_A, chips=()):
    """Um lado do duelo: nome, logo, cor e até 4 traços curtos.

    Args:
        name (str): Nome do lado.
        logo (Optional[str]): Nome da imagem da logo.
        color (str): Cor.
        chips (list): Até 4 traços curtos.

    Returns:
        dict: O lado.
    """
    limit(len(chips) <= 4 and all(len(chip) <= 34 for chip in chips), f"Side '{name}': no máx. 4 chips de 34 caracteres")
    return {"name": name, "logo": logo, "asp": rounded_aspect(logo), "color": color, "chips": list(chips)}


def Round(n, title, a, b, sub="", at=None, word="ROUND"):
    """Cartela de round: os dois lados nas pontas e o número no meio.

    Args:
        n (int): Número do round.
        title (str): Título.
        a (dict): Lado A.
        b (dict): Lado B.
        sub (str): Subtítulo.
        at (Union[str, tuple, float]): Quando a peça entra: a palavra falada, (palavra, segundo aproximado) ou o segundo.
        word (str): Palavra antes do número.

    Returns:
        dict: A peça.
    """
    limit(len(title) <= 34 and len(sub) <= 60, f"Round {n}: título <= 34 e sub <= 60 caracteres")
    return piece("center", "round", at, n=str(n), title=title, sub=sub, a=a, b=b, word=word)


def Duel(a, b, focus="both", at=None):
    """Os dois lados frente a frente. focus "A" ou "B" apaga o conteúdo do outro; "winA" ou "winB" dá o veredito.

    Args:
        a (dict): Lado A.
        b (dict): Lado B.
        focus (Optional[str]): A, B, winA ou winB.
        at (Union[str, tuple, float]): Quando a peça entra: a palavra falada, (palavra, segundo aproximado) ou o segundo.

    Returns:
        dict: A peça.
    """
    limit(focus in ("both", "A", "B", "winA", "winB"), "Duel: focus = both|A|B|winA|winB")
    return piece("center", "duel", at, a=a, b=b, focus=focus)


def FpsChart(title, a, b, games, hw="", avg=None, unit="FPS", at=None):
    """Desempenho em jogos: [(jogo, valor de A, valor de B[, etiqueta[, capa]])]; valor None = não abre. avg: (média A, média B).

    Args:
        title (str): Título.
        a (dict): Lado A.
        b (dict): Lado B.
        games (list): Jogos, com o valor de cada lado.
        hw (str): Computador usado no teste.
        avg (Optional[tuple]): Média de cada lado.
        unit (str): Unidade dos valores.
        at (Union[str, tuple, float]): Quando a peça entra: a palavra falada, (palavra, segundo aproximado) ou o segundo.

    Returns:
        dict: A peça.
    """
    limit(2 <= len(games) <= 7, "FpsChart: 2 a 7 jogos")
    rows = []
    for name, value_a, value_b, *extra in games:
        limit(len(name) <= 30, f"FpsChart: nome do jogo '{name}' > 30 caracteres")
        cover = extra[1] if len(extra) > 1 else None
        rows.append({"name": name, "a": value_a, "b": value_b, "tag": extra[0] if extra else "", "img": cover, "imgAsp": rounded_aspect(cover) if cover else 1.3})
    return piece("center", "fps", at, title=title, hw=hw, a=a, b=b, games=rows, avg={"a": avg[0], "b": avg[1]} if avg else None, unit=unit)


def Bars(title, items, unit="", note="", at=None):
    """De 2 a 5 barras: [(rótulo, valor, texto mostrado, cor, logo ou None)].

    Args:
        title (str): Título.
        items (list): Barras, como (rótulo, valor, texto, cor, logo ou None).
        unit (str): Unidade dos valores.
        note (str): Observação.
        at (Union[str, tuple, float]): Quando a peça entra: a palavra falada, (palavra, segundo aproximado) ou o segundo.

    Returns:
        dict: A peça.
    """
    limit(2 <= len(items) <= 5, "Bars: 2 a 5 barras")
    long_labels = [label for label, *_ in items if len(label) > BARS_LABEL_MAX]
    limit(not long_labels, f"Bars '{title}': rótulo(s) com mais de {BARS_LABEL_MAX} caracteres vazam da coluna: {long_labels} — encurte (ex.: 'Mint rec.') e deixe o detalhe no valor/nota")
    rows = [{"label": label, "value": float(value), "text": text, "color": color, "logo": logo, "asp": rounded_aspect(logo)} for label, value, text, color, logo in items]
    return piece("center", "bars", at, title=title, unit=unit, note=note, items=rows)


def Verdict(label, result, color, sub="", logo=None, at=None):
    """Selo do vencedor do round.

    Args:
        label (str): Rótulo mostrado na tela.
        result (str): Vencedor.
        color (str): Cor.
        sub (str): Subtítulo.
        logo (Optional[str]): Nome da imagem da logo.
        at (Union[str, tuple, float]): Quando a peça entra: a palavra falada, (palavra, segundo aproximado) ou o segundo.

    Returns:
        dict: A peça.
    """
    limit(len(result) <= 26 and len(sub) <= 70, f"Verdict '{result}': resultado <= 26 e sub <= 70 caracteres")
    return piece("center", "verdict", at, label=label, result=result, sub=sub, color=color, logo=logo, asp=rounded_aspect(logo))


def Profile(n, title, traits, edition, color, logo=None, tag=None, at=None):
    """Carta de perfil do veredito: até 3 traços e a edição recomendada. `tag` é o nome curto usado no resumo.

    Args:
        n (int): Número da carta.
        title (str): Título.
        traits (list): Até 3 traços.
        edition (str): Edição recomendada.
        color (str): Cor.
        logo (Optional[str]): Nome da imagem da logo.
        tag (str): Etiqueta curta.
        at (Union[str, tuple, float]): Quando a peça entra: a palavra falada, (palavra, segundo aproximado) ou o segundo.

    Returns:
        dict: A peça.
    """
    limit(len(traits) <= 3 and all(len(trait) <= 60 for trait in traits), f"Profile {n}: até 3 traços de 60 caracteres")
    profile = {"title": title, "traits": list(traits), "edition": edition, "color": color, "logo": logo, "asp": rounded_aspect(logo), "tag": tag or title}
    return piece("center", "profile", at, n=str(n), profile=profile)


def ProfileRow(profiles, at=None):
    """Resumo com todas as cartas de perfil lado a lado (as mesmas Profile já criadas).

    Args:
        profiles (list): Cartas criadas com Profile.
        at (Union[str, tuple, float]): Quando a peça entra: a palavra falada, (palavra, segundo aproximado) ou o segundo.

    Returns:
        dict: A peça.
    """
    return piece("center", "profiles", at, profiles=[profile["props"]["profile"] for profile in profiles])


def ScoreStrip(results, at=None, word="ROUND"):
    """Placar final, um cartão por round: [(tema, resultado, cor)].

    Args:
        results (list): Rounds, como (tema, resultado, cor).
        at (Union[str, tuple, float]): Quando a peça entra: a palavra falada, (palavra, segundo aproximado) ou o segundo.
        word (str): Palavra antes do número.

    Returns:
        dict: A peça.
    """
    return piece("center", "scorestrip", at, word=word, results=[{"label": label, "result": result, "winner": "", "color": color} for label, result, color in results])


# ---------- cenas ----------
def GraphScene(id, entry, items, dir="LR", links=()):
    """Grafo em tela cheia. Sem setas, vira uma fileira lado a lado.

    Args:
        id (str): Identificador da cena ou do item.
        entry (Any): Quando a cena entra.
        items (list): Itens do grafo.
        dir (str): LR, da esquerda para a direita, ou TB, de cima para baixo.
        links (list): Ligações extras entre itens, como pares de identificadores.

    Returns:
        dict: A cena.
    """
    return {"kind": "graph", "id": id, "entry": entry, "items": items, "dir": dir, "links": list(links)}


def ListItem(id, entry, idx, pieces, menu=True, sub="", logo=None):
    """Item da lista: o menu aparece na troca e depois vêm as peças. `logo` é a do assunto do item.

    Args:
        id (str): Identificador da cena ou do item.
        entry (Any): Quando a cena entra.
        idx (int): Posição na lista.
        pieces (list): Peças da cena.
        menu (bool): Mostra o menu na troca.
        sub (str): Subtítulo.
        logo (Optional[str]): Nome da imagem da logo.

    Returns:
        dict: A cena.
    """
    return {"kind": "item", "id": id, "entry": entry, "idx": idx, "pieces": pieces, "menu": menu, "sub": sub, "logo": logo}


def Section(id, entry, tag, title, sub, logos=()):
    """Cartela de abertura de uma parte, com logos pequenas do mesmo tamanho.

    Args:
        id (str): Identificador da cena ou do item.
        entry (Any): Quando a cena entra.
        tag (str): Etiqueta curta.
        title (str): Título.
        sub (str): Subtítulo.
        logos (list): Logos pequenas.

    Returns:
        dict: A cena.
    """
    return {"kind": "section", "id": id, "entry": entry, "pieces": [piece("center", "section", None, tag=tag, title=title, sub=sub, logos=list(logos))]}


def Block(id, entry, pieces):
    """Trecho de animação do webdoc: as mesmas peças dos itens, sem menu nem cartela.

    Args:
        id (str): Identificador da cena ou do item.
        entry (Any): Quando a cena entra.
        pieces (list): Peças da cena.

    Returns:
        dict: A cena.
    """
    return {"kind": "section", "id": id, "entry": entry, "pieces": pieces}


def Timeline(id, entry, items, milestones):
    """Linha do tempo. items: [dict(year, name, logo, color, acronym)]; milestones: [(índice do item, "palavra" ou None)].

    Args:
        id (str): Identificador da cena ou do item.
        entry (Any): Quando a cena entra.
        items (list): Marcos, com year, name, logo, color e acronym.
        milestones (list): Pares (posição do item, palavra ou None).

    Returns:
        dict: A cena.
    """
    return {"kind": "timeline", "id": id, "entry": entry, "items": items, "milestones": milestones}


def BrollWindow(id, entry, label=None, data=None, logo=None, dur_label=5.0):
    """Janela de vídeo do webdoc, com no máximo um rótulo pequeno no canto inferior esquerdo.

    Args:
        id (str): Identificador da cena ou do item.
        entry (Any): Quando a cena entra.
        label (str): Rótulo mostrado na tela.
        data (str): Data ou detalhe do rótulo.
        logo (Optional[str]): Nome da imagem da logo.
        dur_label (float): Tempo do rótulo na tela, em segundos.

    Returns:
        dict: A cena.
    """
    limit(len(label or "") <= 40, f"B '{id}': rotulo > 40 caracteres")
    return {"kind": "broll", "id": id, "entry": entry, "label": label, "data": data, "logo": bring_asset(logo), "dur_label": dur_label}


def ShortList(id, entry, title, items, color="#66d9ef", pauses=None):
    """Lista curta dentro do vídeo: cartões numerados que entram um a um.

    Args:
        id (str): Identificador da cena ou do item.
        entry (Any): Quando a cena entra.
        title (str): Título.
        items (list): Cartões, como ("ic:nome", "rótulo", at).
        color (str): Cor.
        pauses (list): Pares (início, fim), em segundos ou `at`, em que a lista some para rodar B-roll e volta inteira.

    Returns:
        dict: A cena.
    """
    limit(2 <= len(items) <= 10, f"ShortList '{id}': use de 2 a 10 itens (tem {len(items)})")
    for _, label, _ in items:
        limit(len(label) <= 30, f"ShortList '{id}': rotulo '{label}' > 30 caracteres")
    return {"kind": "shortlist", "id": id, "entry": entry, "title": title, "items": items, "color": color, "pauses": list(pauses or [])}


def Impact(id, entry, lines, tag="atenção", style=None):
    """Título de impacto em tela cheia. Cores no texto: *rosa*, *v:verde*, *a:azul*, *l:laranja*, *y:amarelo*, *r:roxo*.

    Args:
        id (str): Identificador da cena ou do item.
        entry (Any): Quando a cena entra.
        lines (list): Linhas de texto.
        tag (str): Etiqueta curta.
        style (str): Estilo.

    Returns:
        dict: A cena.
    """
    return {"kind": "impact", "id": id, "entry": entry, "lines": lines, "tag": tag, "style": style}


def Empty(id, entry):
    """Nada na tela até a próxima cena.

    Args:
        id (str): Identificador da cena ou do item.
        entry (Any): Quando a cena entra.

    Returns:
        dict: A cena.
    """
    return {"kind": "empty", "id": id, "entry": entry}


# ---------- logos automáticas ----------
def expand_logos(scenes):
    """Põe a logo do assunto antes de cada Stat e Facts dos itens da lista, sem repetir a que já está na tela.

    Args:
        scenes (list): Cenas do plano.
    """
    for scene in scenes:
        if scene["kind"] != "item":
            continue
        pieces, shown = [], None
        for current in scene["pieces"]:
            if current["kind"] in ("stat", "facts"):
                logo = current.get("logo") or scene.get("logo")
                limit(logo or not settings.pieces_require_logo, f"item '{scene['id']}': {current['kind']} sem logo (passe logo= na peça ou ListItem(..., logo=...)): quadro só com texto à direita fica vazio")
                moment = current["at"][1] if isinstance(current["at"], tuple) else None
                if logo and not still_on_screen(scene["id"], shown, logo, moment):
                    pieces.append(FreeLogo(logo, at=current["at"]))
                    shown = (logo, moment)
            pieces.append(current)
        scene["pieces"] = pieces


def still_on_screen(scene_id, shown, logo, moment):
    """A mesma logo entrou antes e nenhum clipe começou desde então?

    Args:
        scene_id (str): Identificador da cena.
        shown (Optional[tuple]): Última logo mostrada e o instante dela.
        logo (Optional[str]): Nome da imagem da logo.
        moment (float): Instante, em segundos.

    Returns:
        bool: True se ainda está na tela.
    """
    if not shown or shown[0] != logo or shown[1] is None or moment is None:
        return False
    return not any(shown[1] < start < moment for start, _ in state.clip_windows.get(scene_id, []))

