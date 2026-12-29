"""NEXUS AI - fase 1 (Windows, macOS, Linux)"""
import array, difflib, json, math, os, platform, queue, random, re, shutil, subprocess, tempfile, threading, time, wave
import tkinter as tk
import unicodedata, urllib.parse, urllib.request, webbrowser
from pathlib import Path

SO = platform.system()                      # Windows | Darwin | Linux
CASA = Path.home()
IA_URL = os.getenv("NEXUS_URL", "http://localhost:11434/v1/chat/completions")
IA_MODELO = os.getenv("NEXUS_MODEL", "llama3.1")
IA_CHAVE = os.getenv("NEXUS_KEY", "")
ui = queue.Queue()                          # só a thread principal mexe na tela

APPS = {  # nome falado: (Windows, macOS, Linux)
    "navegador": ("chrome", "Google Chrome", "firefox"),
    "editor de codigo": ("code", "Visual Studio Code", "code"),
    "bloco de notas": ("notepad", "TextEdit", "gedit"),
    "calculadora": ("calc", "Calculator", "gnome-calculator"),
    "arquivos": ("explorer", "Finder", "nautilus"),
    "configuracoes": ("ms-settings:", "System Settings", "gnome-control-center"),
}

def limpar(t):
    t = unicodedata.normalize("NFD", t.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn").strip(" .!?")

def app_real(nome):
    i = {"Windows": 0, "Darwin": 1}.get(SO, 2)
    real = APPS.get(limpar(nome), (nome,) * 3)[i]
    if not re.fullmatch(r"[\w .:+-]+", real):
        raise ValueError("Nome de aplicativo inválido")
    return real

def abrir_sistema(nome):
    a = app_real(nome)
    if SO == "Windows":
        os.startfile(a)
    elif SO == "Darwin":
        subprocess.run(["open", "-a", a], check=True)
    else:
        exe = shutil.which(a) or shutil.which(a.lower())
        if not exe:
            raise FileNotFoundError(f"Não encontrei o programa {nome}")
        subprocess.Popen([exe])
    return f"Abrindo {nome}."

def fechar(nome):
    a = app_real(nome)
    if SO == "Windows":
        subprocess.run(["taskkill", "/IM", a + ".exe"], check=True)
    elif SO == "Darwin":
        subprocess.run(["osascript", "-e", f'quit app "{a}"'], check=True)
    else:
        subprocess.run(["pkill", "-x", a], check=True)
    return f"Pedi para fechar {nome}."

def caminho(nome):
    """Só permite caminhos dentro da pasta do usuário."""
    p = (CASA / "Documents" / nome).resolve()
    if CASA.resolve() not in p.parents:
        raise PermissionError("Fora da sua pasta pessoal")
    return p

def criar_pasta(nome):
    p = caminho(nome)
    p.mkdir(parents=True, exist_ok=True)
    return f"Pasta pronta em {p}."

def excluir(nome):
    from send2trash import send2trash
    p = caminho(nome)
    if not p.exists():
        raise FileNotFoundError(f"{p} não existe")
    send2trash(str(p))
    return f"{nome} foi para a lixeira."

def organizar(_=""):
    pasta = CASA / "Downloads"
    tipos = {"Imagens": ".jpg .jpeg .png .gif .webp", "Documentos": ".pdf .doc .docx .txt .xlsx .pptx",
             "Videos": ".mp4 .mkv .mov .avi", "Musicas": ".mp3 .wav .flac", "Compactados": ".zip .rar .7z .gz"}
    n = 0
    for f in list(pasta.iterdir()):
        for tipo, exts in tipos.items():
            if f.is_file() and f.suffix.lower() in exts.split():
                destino = pasta / tipo / f.name
                destino.parent.mkdir(exist_ok=True)
                if not destino.exists():      # nunca sobrescreve
                    f.rename(destino)
                    n += 1
    return f"Organizei {n} arquivos em Downloads."

def pesquisar(termo):
    webbrowser.open("https://www.google.com/search?q=" + urllib.parse.quote(termo))
    return f"Pesquisando {termo}."

def teclas(*k):
    import pyautogui
    mod = "command" if SO == "Darwin" else "ctrl"
    pyautogui.hotkey(*[mod if x == "mod" else x for x in k])

def digitar(texto):
    import pyperclip
    time.sleep(3)                             # tempo para focar o campo
    pyperclip.copy(texto)
    teclas("mod", "v")
    return "Texto digitado."

def midia(tecla):
    import pyautogui
    pyautogui.press(tecla)
    return "Feito."

def chave_claude():
    arq = Path(__file__).resolve().parent / "anthropic_key.txt"
    return os.getenv("ANTHROPIC_API_KEY") or (arq.read_text().strip() if arq.exists() else "")

def pedir_json(url, corpo, cab, espera=600):
    req = urllib.request.Request(url, json.dumps(corpo).encode(), {"Content-Type": "application/json", **cab})
    with urllib.request.urlopen(req, timeout=espera) as r:
        return json.load(r)

def ia(sistema, msgs):
    """Claude (se houver chave) ou Ollama/serviço compatível."""
    if chave_claude():
        d = pedir_json("https://api.anthropic.com/v1/messages",
                       {"model": "claude-opus-5-6", "max_tokens": 16000, "system": sistema, "messages": msgs},
                       {"x-api-key": chave_claude(), "anthropic-version": "2023-06-01"})
        return "".join(b.get("text", "") for b in d["content"])
    d = pedir_json(IA_URL, {"model": IA_MODELO, "messages": [{"role": "system", "content": sistema}, *msgs]},
                   {"Authorization": f"Bearer {IA_CHAVE}"})
    return d["choices"][0]["message"]["content"]

def musica(nome):
    busca = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(nome)
    try:                                       # pega o primeiro vídeo do resultado
        req = urllib.request.Request(busca, headers={"User-Agent": "Mozilla/5.0"})
        html = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "ignore")
        busca = "https://www.youtube.com/watch?v=" + re.search(r'"videoId":"([\w-]{11})"', html)[1]
    except Exception:
        pass
    webbrowser.open(busca)
    return f"Tocando {nome}."

def jogos_steam():
    raiz = Path({"Windows": r"C:\Program Files (x86)\Steam", "Darwin": str(CASA / "Library/Application Support/Steam")}
                .get(SO, str(CASA / ".steam/steam")))
    if SO == "Windows":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
                raiz = Path(winreg.QueryValueEx(k, "SteamPath")[0])
        except OSError:
            pass
    pastas = {raiz}
    vdf = raiz / "steamapps" / "libraryfolders.vdf"
    if vdf.exists():
        pastas |= {Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"(.+?)"', vdf.read_text("utf-8", "ignore"))}
    jogos = {}
    for pasta in pastas:
        for m in (pasta / "steamapps").glob("appmanifest_*.acf"):
            t = m.read_text("utf-8", "ignore")
            nome = re.search(r'"name"\s+"(.+?)"', t)
            if nome:
                jogos[limpar(nome[1])] = m.stem.split("_")[1]
    return jogos

def lancar(url):
    if SO == "Windows":
        os.startfile(url)
    else:
        subprocess.run(["open" if SO == "Darwin" else "xdg-open", url], check=True)

def jogar(nome):
    n = limpar(nome)
    if "roblox" in n:
        lancar("roblox://")
    elif re.search(r"beam ?ng", n):
        lancar("steam://rungameid/284160")
    else:
        destino = achar(nome)
        if not destino:
            lancar("steam://open/games")
            raise FileNotFoundError(f"não achei {nome}. Diga: minha biblioteca de jogos é essa")
        lancar(destino)
    return f"Abrindo {nome}."

def fazer_jogo(tema):
    ui.put(("log", "Criando o jogo, pode demorar..."))
    txt = ia("Crie um jogo completo e divertido em um único arquivo HTML, sem arquivos externos. "
             "Responda só com o HTML.", [{"role": "user", "content": tema}])
    ini, fim = txt.lower().find("<!doctype"), txt.lower().rfind("</html>")
    if ini < 0 or fim < 0:
        raise ValueError("a IA não devolveu um jogo completo")
    pasta = CASA / "Documents" / "NexusJogos"
    pasta.mkdir(parents=True, exist_ok=True)
    arq = pasta / f"jogo_{int(time.time())}.html"
    arq.write_text(txt[ini:fim + 7], encoding="utf-8")
    webbrowser.open(arq.as_uri())
    return "Jogo pronto."

BIBLIOTECA = Path(__file__).resolve().parent / "biblioteca.txt"

def atalhos():
    """Jogos da Steam, atalhos do Windows e a pasta que você indicar."""
    achados = {}
    pastas = [CASA / "Desktop", CASA / "OneDrive" / "Desktop"]
    for var in ("APPDATA", "PROGRAMDATA"):
        if os.getenv(var):
            pastas.append(Path(os.getenv(var)) / "Microsoft/Windows/Start Menu/Programs")
    if BIBLIOTECA.exists():
        pastas.append(Path(BIBLIOTECA.read_text("utf-8").strip()))
    for pasta in pastas:
        for ext in ("lnk", "url", "exe"):
            for f in pasta.rglob("*." + ext):
                if not re.search("unins|desinstal|setup|crash", f.stem, re.I):
                    achados[limpar(f.stem)] = str(f)
    achados.update({n: "steam://rungameid/" + i for n, i in jogos_steam().items()})
    return achados

def achar(nome):
    todos, n = atalhos(), limpar(nome)
    curto = {k.replace(" ", ""): v for k, v in todos.items()}
    alvo = n.replace(" ", "")
    if alvo in curto:
        return curto[alvo]
    parte = next((k for k in curto if len(alvo) > 3 and alvo in k), None)
    perto = [parte] if parte else difflib.get_close_matches(alvo, curto, 1, .75)
    return curto[perto[0]] if perto else None

def navegador():
    if SO == "Windows":
        import pygetwindow as gw
        for w in gw.getAllWindows():
            if re.search("Google Chrome|Edge|Firefox|Opera|Brave", w.title):
                if w.isMinimized:
                    w.restore()
                w.maximize()
                w.activate()
                return "O navegador já estava aberto. Coloquei em tela cheia."
    webbrowser.open("https://www.google.com")
    return "Abrindo o navegador."

def abrir(nome):
    n = limpar(nome)
    if n == "navegador":
        return navegador()
    if n == "steam":
        lancar("steam://open/main")
        return "Abrindo a Steam."
    if "roblox" in n or re.search(r"beam ?ng", n):
        return jogar(nome)
    if n not in APPS and (destino := achar(nome)):
        lancar(destino)
        return f"Abrindo {nome}."
    return abrir_sistema(nome)

def perguntar_claude(pedido):
    webbrowser.open("https://claude.ai/new?q=" + urllib.parse.quote(pedido))
    return "Levei seu pedido para o Claude."

def biblioteca(_=""):
    ui.put(("biblioteca", None))
    return "Escolha a pasta dos seus jogos."

def tela_cheia(_=""):
    import pyautogui
    pyautogui.press("f11")
    return "Feito."

ACOES = {"claude": perguntar_claude, "biblioteca": biblioteca, "tela_cheia": tela_cheia,
         "abrir": abrir, "fechar": fechar, "pasta": criar_pasta, "excluir": excluir,
         "organizar": organizar, "pesquisar": pesquisar, "digitar": digitar, "midia": midia,
         "musica": musica, "jogar": jogar, "jogo": fazer_jogo,
         "zoom_mais": lambda _: (teclas("mod", "+"), "Zoom aumentado.")[1],
         "zoom_menos": lambda _: (teclas("mod", "-"), "Zoom reduzido.")[1]}
SENSIVEIS = {"excluir", "fechar", "organizar", "digitar"}

REGRAS = [
    (r"(?:(?:abra|abre|abrir) o navegador e )?(?:pede|peca|pedir|pergunta|pergunte|perguntar) (?:pro|para o|ao) claude (?:para |pra |que )?(.+)", "claude"),
    (r"(?:a )?minha bib[il]*oteca de jogos (?:e|eh) ess?a", "biblioteca"),
    (r"(?:coloque |coloca |deixa |deixe )?(?:em )?tela cheia", "tela_cheia"),
    (r"(?:toque|toca|tocar|bota|coloque para tocar) (?:a )?(?:musica )?(.+)", "musica"),
    (r"(?:faca|fazer|faz|crie|criar) (?:um )?jogo (.+)", "jogo"),
    (r"(?:jogar|jogue|joga|execute|executar) (?:o |a )?(.+)", "jogar"),
    (r"(?:abra|abrir|abre|faz) (?:o |a )?(?:aplicativo |jogo )?(beam ?ng(?:[ .]?drive)?|roblox)", "jogar"),
    (r"(?:organize|organizar) .*(?:arquivos|downloads)", "organizar"),
    (r"(?:crie|criar) (?:uma )?pasta (?:chamada )?(.+)", "pasta"),
    (r"(?:exclua|excluir|apague|apagar) (?:o arquivo |a pasta )?(.+)", "excluir"),
    (r"(?:pesquise|pesquisar|procure) (?:sobre |por )?(.+)", "pesquisar"),
    (r"(?:abra|abrir|abre) (?:o |a |as )?(?:meu |minha )?(.+)", "abrir"),
    (r"(?:feche|fechar|fecha) (?:o |a )?(.+)", "fechar"),
    (r"(?:digite|escreva) (.+)", "digitar"),
    (r"(?:aumente|aumentar) o zoom", "zoom_mais"),
    (r"(?:diminua|diminuir) o zoom", "zoom_menos"),
]

def interpretar(cmd):
    """Comandos diretos: funcionam sem IA. Devolve [(ação, alvo)] ou None."""
    base = limpar(cmd)
    if re.search(r" e (abra|pesquise|crie|feche) ", base):
        return None                           # tarefa composta: a IA planeja
    for padrao, acao in REGRAS:
        m = re.fullmatch(padrao, base)
        if m:
            original = cmd.strip(" .!?")
            alvo = original[m.start(1):m.end(1)] if m.groups() else ""
            return [(acao, alvo)]
    if base in ("pausar", "pausa", "tocar"):
        return [("midia", "playpause")]

memoria = []                                   # só na RAM; some ao fechar

def pensar(cmd):
    sistema = ('Você é o NEXUS. Responda SOMENTE em JSON: {"fala":"resposta curta no idioma do usuário",'
               '"passos":[{"acao":"...","alvo":"..."}]}. Ações: ' + ", ".join(ACOES) +
               ". Use passos vazios para conversa. Não invente ações.")
    txt = ia(sistema, [*memoria[-10:], {"role": "user", "content": cmd}])
    memoria.extend([{"role": "user", "content": cmd}, {"role": "assistant", "content": txt}])
    d = json.loads(txt[txt.index("{"):txt.rindex("}") + 1])
    return d.get("fala", ""), [(p["acao"], p.get("alvo", "")) for p in d.get("passos", []) if p["acao"] in ACOES]

VOZ_ID = "81acc550c8044134b196968563794771"
AQUI = Path(__file__).resolve().parent
fala = None                                    # (início, volumes) enquanto fala

def chave_voz():
    arq = AQUI / "fish_key.txt"
    return os.getenv("FISH_API_KEY") or (arq.read_text().strip() if arq.exists() else "")

def voz_fish(texto):
    global fala
    corpo = json.dumps({"text": texto, "reference_id": VOZ_ID, "format": "wav"}).encode()
    req = urllib.request.Request("https://api.fish.audio/v1/tts", corpo, {
        "Authorization": f"Bearer {chave_voz()}", "Content-Type": "application/json",
        "model": os.getenv("FISH_MODEL", "s2.1-pro-free")})
    with urllib.request.urlopen(req, timeout=60) as r:
        dados = r.read()
    arq = str(Path(tempfile.gettempdir()) / "nexus_voz.wav")
    Path(arq).write_bytes(dados)
    with wave.open(arq) as w:                  # volume a cada 50 ms move a boca
        passo, vol = max(1, w.getframerate() // 20), []
        while (q := w.readframes(passo)):
            a = array.array("h", q[:len(q) // 2 * 2])
            vol.append(sum(map(abs, a)) / max(1, len(a)))
    pico = max(vol, default=1) or 1
    fala = (time.time(), [v / pico for v in vol])
    if SO == "Windows":
        import winsound
        winsound.PlaySound(arq, winsound.SND_FILENAME)
    else:
        subprocess.run(["afplay" if SO == "Darwin" else "aplay", arq], check=True)

def voz_grave(texto):
    """Voz neural masculina em português, mais grave (não precisa de chave)."""
    global fala
    import edge_tts, pygame
    arq = str(Path(tempfile.gettempdir()) / f"nexus_{time.time_ns()}.mp3")
    edge_tts.Communicate(texto, "pt-BR-AntonioNeural", pitch="-18Hz", rate="-8%").save_sync(arq)
    pygame.mixer.init()
    pygame.mixer.music.load(arq)
    fala = (time.time(), None)
    pygame.mixer.music.play()
    while pygame.mixer.music.get_busy():
        time.sleep(.05)
    pygame.mixer.music.unload()
    os.remove(arq)

def voz_sistema(texto):
    try:
        if SO == "Darwin":
            subprocess.run(["say", "--", texto])
        elif SO == "Windows":
            ps = ("Add-Type -AssemblyName System.Speech;"
                  "(New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak($env:FALA)")
            subprocess.run(["powershell", "-NoProfile", "-Command", ps], env={**os.environ, "FALA": texto})
        else:
            subprocess.run(["spd-say", "-w", "-l", "pt-BR", "--", texto])
    except OSError:
        pass

def falar(texto):
    global fala
    ui.put(("log", "Nexus: " + texto))
    try:
        if chave_voz():
            try:
                return voz_fish(texto)
            except Exception as e:
                ui.put(("log", f"Voz Fish falhou ({e}). Usando a voz do sistema."))
        try:
            return voz_grave(texto)
        except Exception as e:
            ui.put(("log", f"Voz grave falhou ({e})."))
        fala = (time.time(), None)
        voz_sistema(texto)
    finally:
        fala = None

pendentes = []
trava = threading.Lock()

def executar(passos, confirmado=False):
    for i, (acao, alvo) in enumerate(passos):
        if acao in SENSIVEIS and not confirmado:
            pendentes[:] = passos[i:]
            resumo = "; ".join(f"{a} {b}" for a, b in pendentes)
            return falar(f"Vou {resumo}. Diga confirmar ou cancelar.")
        try:
            falar(ACOES[acao](alvo))
        except Exception as e:
            return falar(f"Falhou em {acao}: {e}")   # para no primeiro erro

SAIR = r"sair|(?:feche|fechar|fecha|encerre|encerrar) (?:o |a )?(?:nexus(?: ai)?|programa|aplicativo)"

def tratar(cmd):
    with trava:
        ui.put(("log", "Você: " + cmd))
        ui.put(("estado", "pensando"))
        c = limpar(cmd)
        if re.fullmatch(SAIR, c):
            ui.put(("sair", None))
            return
        if pendentes:
            passos = pendentes[:]
            pendentes.clear()
            if c == "confirmar":
                executar(passos, True)
            else:
                falar("Cancelado.")
        elif (passos := interpretar(cmd)):
            executar(passos)
        else:
            try:
                fala, passos = pensar(cmd)
                if fala:
                    falar(fala)
                executar(passos)
            except Exception as e:
                falar("Não consegui usar o modelo de IA. Verifique se ele está rodando.")
                ui.put(("log", str(e)))
        ui.put(("estado", "parado"))

mic_on, cam_on = threading.Event(), threading.Event()

def ouvir():
    try:
        import speech_recognition as sr
        rec, ativo_ate = sr.Recognizer(), 0
        with sr.Microphone() as fonte:
            rec.adjust_for_ambient_noise(fonte, 1)
            while mic_on.is_set():
                ui.put(("estado", "ouvindo" if time.time() < ativo_ate else "parado"))
                try:
                    audio = rec.listen(fonte, timeout=3, phrase_time_limit=10)
                    frase = rec.recognize_google(audio, language="pt-BR")
                except (sr.WaitTimeoutError, sr.UnknownValueError):
                    continue
                if not mic_on.is_set():
                    break
                m = re.search(r"\b(nexus|nexos|nex)\b[,.]?\s*(.*)", frase, re.I)
                cmd = m.group(2) if m else (frase if time.time() < ativo_ate else None)
                if cmd is None:
                    continue
                if cmd:
                    tratar(cmd)
                else:
                    falar("Estou ouvindo.")
                ativo_ate = time.time() + 25  # conversa contínua
    except Exception as e:
        ui.put(("log", f"Microfone: {e}"))
        mic_on.clear()
    ui.put(("estado", "parado"))

def gestos():
    try:
        import cv2, mediapipe as mp, pyautogui
        maos = mp.solutions.hands.Hands(max_num_hands=1, min_detection_confidence=0.7)
        cam = cv2.VideoCapture(0)
        W, H = pyautogui.size()
        trilha, pose_ant, desde, espera, pinca_ant, ativo = [], None, 0, 0, None, 0
        while cam_on.is_set():
            ok, img = cam.read()
            if not ok:
                raise RuntimeError("câmera indisponível")
            res = maos.process(cv2.cvtColor(cv2.flip(img, 1), cv2.COLOR_BGR2RGB))
            if not res.multi_hand_landmarks:
                ui.put(("dedos", []))
                trilha, pose_ant, pinca_ant = [], None, None
                continue
            p, agora = res.multi_hand_landmarks[0].landmark, time.time()
            d = lambda a, b: math.hypot(p[a].x - p[b].x, p[a].y - p[b].y)
            dedos = [d(t, 0) > d(t - 2, 0) * 1.15 for t in (8, 12, 16, 20)]
            pose = ("aberta" if all(dedos) else "fechada" if not any(dedos) and d(4, 8) > d(0, 9) * .35
                    else "apontar" if dedos == [True, False, False, False] else "pinca")
            if pose != pose_ant:
                pose_ant, desde, trilha, pinca_ant = pose, agora, [], None
            x, y = int(p[9].x * W), int(p[9].y * H)
            pontas = [p[t] for t, up in zip((8, 12, 16, 20), dedos) if up]
            if d(4, 17) > d(3, 17) * 1.15:
                pontas.append(p[4])
            ui.put(("dedos", [(int(q.x * W), int(q.y * H)) for q in pontas]))
            if pose == "aberta" and agora - desde > .6:
                ativo = agora + 6                      # modo de controle
            if agora > ativo or agora < espera:
                trilha = []
                continue
            if pose == "aberta":
                trilha = [t for t in trilha if agora - t[0] < .4] + [(agora, p[9].x, p[9].y)]
                dx, dy = p[9].x - trilha[0][1], p[9].y - trilha[0][2]
                acao = None
                if abs(dx) > .25:
                    acao, k = ("Próximo", ("right",)) if dx > 0 else ("Anterior", ("left",))
                elif dy > .22:
                    acao, k = "Minimizar", {"Windows": ("win", "down"), "Darwin": ("command", "m")}.get(SO, ("win", "h"))
                if acao:
                    ui.put(("log", "Gesto: " + acao))
                    teclas(*k)
                    trilha, espera = [], agora + 1.2
            elif pose == "pinca":
                abertura = d(4, 8) / d(0, 9)
                if pinca_ant is not None and abs(abertura - pinca_ant) > .25:
                    teclas("mod", "+" if abertura > pinca_ant else "-")
                    pinca_ant, espera = abertura, agora + .35
                elif pinca_ant is None:
                    pinca_ant = abertura
            elif pose == "apontar":
                mx, my = int(min(max(p[8].x, .02), .98) * W), int(min(max(p[8].y, .02), .98) * H)
                pyautogui.moveTo(mx, my, _pause=False)
                trilha = [t for t in trilha if math.hypot(t[1] - mx, t[2] - my) < 30] + [(agora, mx, my)]
                if agora - trilha[0][0] > 1.2:         # parado 1,2 s = clique
                    pyautogui.click()
                    trilha, espera = [], agora + 1.5
            elif pose == "fechada":
                ui.put(("log", "Segure o punho para fechar...")) if not trilha else None
                trilha = trilha or [agora]
                if agora - trilha[0] > 1.5:
                    teclas("mod", "w")
                    trilha, ativo = [], 0
        cam.release()
    except Exception as e:
        ui.put(("log", f"Gestos: {e}"))
        cam_on.clear()
    ui.put(("dedos", []))

def interface():
    AZUL, ESC, ROSA = "#38b6ff", "#12336b", "#ffe4ef"
    j = tk.Tk()
    j.title("NEXUS AI")
    j.geometry("440x700")
    j.minsize(440, 700)
    j.bind("<F11>", lambda _: j.attributes("-fullscreen", not j.attributes("-fullscreen")))
    j.bind("<Escape>", lambda _: j.attributes("-fullscreen", False))
    j.configure(bg=ROSA)
    c = tk.Canvas(j, width=440, height=490, bg=ROSA, highlightthickness=0)
    c.pack(fill="both", expand=True)

    def oval(x, y, rx, ry=None, cor=AZUL, **k):
        ry = rx if ry is None else ry
        return c.create_oval(x - rx, y - ry, x + rx, y + ry, fill=cor, outline=k.pop("borda", ""), **k)

    def linha(*p, larg=6, cor=ESC, **k):
        return c.create_line(*p, width=larg, fill=cor, capstyle="round", **k)

    # fundo: céu, galhos e flores de cerejeira
    for i in range(49):
        c.create_rectangle(0, i * 10, 440, i * 10 + 10, width=0, fill=f"#ff{190 + i:02x}{214 + i // 2:02x}")
    for galho, larg in (((-10, 60, 90, 75, 170, 40, 240, 48), 13), ((70, 72, 110, 125, 150, 140), 7),
                        ((450, 25, 370, 70, 330, 130), 11), ((370, 70, 300, 55), 6)):
        linha(*galho, larg=larg, cor="#6b3f45", smooth=True)
    sorte = random.Random(7)
    def flor(x, y, r):
        for n in range(5):
            a = n * 1.2566
            oval(x + r * math.cos(a), y + r * math.sin(a), r * .75, cor=sorte.choice(("#ff9fc4", "#ffb7d5", "#fff0f6")))
        oval(x, y, r * .35, cor="#e8558b")
    for cx, cy in ((20, 55), (95, 80), (170, 40), (235, 50), (150, 140), (425, 40), (375, 72), (330, 128), (305, 55)):
        for _ in range(6):
            flor(cx + sorte.randint(-28, 28), cy + sorte.randint(-22, 22), sorte.randint(5, 10))
    c.addtag_all("cenario")
    petalas = [(sorte.randint(0, 440), sorte.randint(0, 490), sorte.uniform(20, 50)) for _ in range(18)]

    log = tk.Text(j, height=7, bg="#fff6fa", fg=ESC, bd=0, wrap="word", state="disabled")
    log.pack(fill="both", expand=True, padx=16, pady=8)
    entrada = tk.Entry(j, bg="white", fg=ESC, bd=6, relief="flat")
    entrada.pack(fill="x", padx=16, pady=(0, 12))

    def enviar(_):
        t = entrada.get().strip()
        entrada.delete(0, "end")
        if t:
            threading.Thread(target=tratar, args=(t,), daemon=True).start()
    entrada.bind("<Return>", enviar)

    threads = {}
    def alternar(flag, alvo):
        if flag.is_set():
            flag.clear()
        elif not (alvo in threads and threads[alvo].is_alive()):
            flag.set()
            threads[alvo] = threading.Thread(target=alvo, daemon=True)
            threads[alvo].start()
    for tag, flag, alvo in (("mic", mic_on, ouvir), ("mao", cam_on, gestos)):
        c.tag_bind(tag, "<Button-1>", lambda _, f=flag, a=alvo: alternar(f, a))

    def botao(x, tag, ligado):
        y, t = 440, ("vivo", tag)
        if foto := fotos.get("microfone" if tag == "mic" else "gesto"):
            oval(x, y, 38, cor=AZUL if ligado else "#8d93a8", borda="white", width=3, tags=t)
            c.create_image(x, y, image=foto, tags=t)
            return
        oval(x, y, 34, cor=AZUL if ligado else "#8d93a8", borda="white", width=3, tags=t)
        if tag == "mic":
            linha(x, y - 15, x, y - 1, larg=14, cor="white", tags=t)
            c.create_arc(x - 14, y - 14, x + 14, y + 12, start=180, extent=180, style="arc", outline="white", width=3, tags=t)
            linha(x, y + 12, x, y + 20, larg=3, cor="white", tags=t)
        else:
            for dx, topo in ((-9, -12), (-3, -18), (3, -19), (9, -14)):
                linha(x + dx, y + 8, x + dx, y + topo, larg=5, cor="white", tags=t)
            linha(x - 9, y + 7, x - 17, y - 3, larg=5, cor="white", tags=t)
            oval(x, y + 9, 12, 11, cor="white", tags=t)
        if not ligado:
            linha(x - 22, y - 22, x + 22, y + 22, larg=4, cor="#d92d55", tags=t)

    def robo(t, estado):
        y = 4 * math.sin(t * 2)                    # flutua
        v = dict(tags="vivo")
        linha(220, 130 + y, 220, 105 + y, **v)
        oval(220, 100 + y, 10, cor="#ffd84d" if estado != "parado" else AZUL, **v)
        for x in (128, 312):
            oval(x, 205 + y, 17, 30, cor=ESC, **v)
        oval(220, 205 + y, 92, 80, borda=ESC, width=4, **v)
        oval(220, 205 + y, 72, 58, cor=ESC, **v)
        pisca = 2 if t % 4 < .12 else 14
        for x in (192, 248):
            oval(x, 188 + y, 11, pisca, cor="#8ff3ff", **v)
        abre = 0
        if (f := fala):
            ini, vol = f
            if vol is None:
                abre = abs(math.sin(t * 14))
            else:
                i = int((t - ini) * 20)
                abre = vol[i] if 0 <= i < len(vol) else 0
        oval(220, 232 + y, 26, 3 + 19 * abre, cor="#ff7aa8" if abre > .1 else "#8ff3ff", **v)
        for x in (142, 298):
            linha(x, 300 + y, x + (-28 if x < 220 else 28), 335 + y, larg=18, cor=AZUL, **v)
        oval(220, 335 + y, 62, 52, borda=ESC, width=4, **v)
        oval(220, 330 + y, 18, cor="#8ff3ff", borda="white", width=3, **v)

    orbes = []
    for _ in range(5):
        o = tk.Toplevel(j)
        o.overrideredirect(True)
        o.attributes("-topmost", True, "-alpha", 0.7)
        cv = tk.Canvas(o, width=28, height=28, bg="magenta", highlightthickness=0)
        cv.create_oval(1, 1, 27, 27, fill=AZUL, outline="white", width=2)
        cv.pack()
        if SO == "Windows":
            o.attributes("-transparentcolor", "magenta")   # bola redonda
        o.withdraw()
        orbes.append(o)

    def tecla(flag, alvo, letra):
        def acao(_):
            if letra and j.focus_get() is entrada and entrada.get():
                return
            alternar(flag, alvo)
            ui.put(("log", ("Microfone" if flag is mic_on else "Gestos") +
                    (" ligando..." if flag.is_set() else " desligado.")))
            return "break"
        return acao
    for flag, alvo, letra, f in ((mic_on, ouvir, "z", "<F2>"), (cam_on, gestos, "x", "<F3>")):
        for onde in (j, entrada):
            for k in (letra, letra.upper()):
                onde.bind(f"<KeyPress-{k}>", tecla(flag, alvo, True))
        j.bind(f, tecla(flag, alvo, False))
    c.bind("<Button-1>", lambda _: c.focus_set())
    j.after(300, lambda: (j.focus_force(), c.focus_set()))

    def imagem(nome, lado, recortar=True):
        for ext in (".png", ".jpg", ".jpeg", ".webp"):
            arq = AQUI / (nome + ext)
            if arq.exists():
                from PIL import Image, ImageDraw, ImageOps, ImageTk
                im = Image.open(arq).convert("RGBA")
                if not recortar:
                    return ImageTk.PhotoImage(ImageOps.fit(im, lado))
                if im.getpixel((0, 0))[3]:     # tira o fundo liso a partir dos cantos
                    for canto in ((0, 0), (im.width - 1, 0), (0, im.height - 1), (im.width - 1, im.height - 1)):
                        ImageDraw.floodfill(im, canto, (0, 0, 0, 0), thresh=40)
                im.thumbnail(lado)
                return ImageTk.PhotoImage(im)

    fotos, medida = {}, {"w": 440, "h": 490, "k": 1.0}

    def ajustar(e):
        if e.width < 100 or e.height < 100:
            return
        c.scale("cenario", 0, 0, e.width / medida["w"], e.height / medida["h"])
        k = min(e.width / 440, e.height / 490)
        medida.update(w=e.width, h=e.height, k=k)
        for n, lado in (("robo", (300, 320)), ("robo_falando", (300, 320)),
                        ("microfone", (70, 70)), ("gesto", (70, 70))):
            fotos[n] = imagem(n, (int(lado[0] * k), int(lado[1] * k)))
        fotos["fundo"] = imagem("fundo", (e.width, e.height), False)
        c.delete("foto_fundo")
        if fotos["fundo"]:
            c.create_image(0, 0, image=fotos["fundo"], anchor="nw", tags="foto_fundo")
    c.bind("<Configure>", ajustar)
    estado = ["parado"]

    def quadro():
        while not ui.empty():
            tipo, v = ui.get()
            if tipo == "log":
                log.config(state="normal")
                log.insert("end", v + "\n")
                log.see("end")
                log.config(state="disabled")
            elif tipo == "estado":
                estado[0] = v
            elif tipo == "sair":
                return j.destroy()
            elif tipo == "biblioteca":
                from tkinter import filedialog
                pasta = filedialog.askdirectory(title="Pasta dos seus jogos")
                if pasta:
                    BIBLIOTECA.write_text(pasta, "utf-8")
                    ui.put(("log", "Biblioteca salva: " + pasta))
            elif tipo == "dedos":
                for i, o in enumerate(orbes):
                    if i < len(v):
                        o.geometry(f"28x28+{v[i][0] - 14}+{v[i][1] - 14}")
                        o.deiconify()
                    else:
                        o.withdraw()
        t = time.time()
        c.delete("vivo")
        if fotos.get("robo"):
            aberta = fala and fotos.get("robo_falando") and int(t * 7) % 2
            pulo = 8 * math.sin(t * (12 if fala else 2))
            c.create_image(220, 220 + pulo, image=fotos["robo_falando" if aberta else "robo"], tags="vivo")
        else:
            robo(t, estado[0])
        botao(175, "mic", mic_on.is_set())
        botao(265, "mao", cam_on.is_set())
        w, h, k = medida["w"], medida["h"], medida["k"]
        c.scale("vivo", 0, 0, k, k)            # amplia e centraliza
        c.move("vivo", (w - 440 * k) / 2, (h - 490 * k) / 2)
        for x, y0, vel in petalas:
            oval((x * w / 440 + 18 * math.sin(t + y0)) % w, (y0 + t * vel) % h, 5, 3, cor="#ff8fbb", tags="vivo")
        j.after(50, quadro)
    quadro()
    j.mainloop()

if __name__ == "__main__":
    interface()
