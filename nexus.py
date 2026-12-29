"""NEXUS AI - fase 1 (Windows, macOS, Linux)"""
import json, math, os, platform, queue, re, shutil, subprocess, threading, time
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

def abrir(nome):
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

ACOES = {"abrir": abrir, "fechar": fechar, "pasta": criar_pasta, "excluir": excluir,
         "organizar": organizar, "pesquisar": pesquisar, "digitar": digitar, "midia": midia,
         "zoom_mais": lambda _: (teclas("mod", "+"), "Zoom aumentado.")[1],
         "zoom_menos": lambda _: (teclas("mod", "-"), "Zoom reduzido.")[1]}
SENSIVEIS = {"excluir", "fechar", "organizar", "digitar"}

REGRAS = [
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
    msgs = [{"role": "system", "content": sistema}, *memoria[-10:], {"role": "user", "content": cmd}]
    req = urllib.request.Request(IA_URL, json.dumps({"model": IA_MODELO, "messages": msgs}).encode(),
                                 {"Content-Type": "application/json", "Authorization": f"Bearer {IA_CHAVE}"})
    with urllib.request.urlopen(req, timeout=90) as r:
        txt = json.load(r)["choices"][0]["message"]["content"]
    memoria.extend([{"role": "user", "content": cmd}, {"role": "assistant", "content": txt}])
    d = json.loads(txt[txt.index("{"):txt.rindex("}") + 1])
    return d.get("fala", ""), [(p["acao"], p.get("alvo", "")) for p in d.get("passos", []) if p["acao"] in ACOES]

def falar(texto):
    ui.put(("log", "Nexus: " + texto))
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
        pass                                  # sem voz no sistema: fica o texto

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
                ui.put(("esfera", None))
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
            ui.put(("esfera", (x, y)))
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
    ui.put(("esfera", None))

def interface():
    FUNDO, AZUL, TXT = "#06142e", "#38b6ff", "#dcefff"
    j = tk.Tk()
    j.title("NEXUS AI")
    j.geometry("440x680")
    j.configure(bg=FUNDO)
    tela = tk.Canvas(j, width=440, height=300, bg=FUNDO, highlightthickness=0)
    tela.pack()
    status = tk.Label(j, bg=FUNDO, fg=AZUL, font=("Segoe UI", 12))
    status.pack()
    log = tk.Text(j, height=12, bg="#0b2048", fg=TXT, bd=0, wrap="word", state="disabled")
    log.pack(fill="both", expand=True, padx=16, pady=8)
    entrada = tk.Entry(j, bg="#0b2048", fg=TXT, insertbackground=TXT, bd=6, relief="flat")
    entrada.pack(fill="x", padx=16)

    def enviar(_):
        c = entrada.get().strip()
        entrada.delete(0, "end")
        if c:
            threading.Thread(target=tratar, args=(c,), daemon=True).start()
    entrada.bind("<Return>", enviar)

    def alternar(flag, alvo, botao, nome):
        t = getattr(botao, "thread", None)
        if flag.is_set():
            flag.clear()
        elif not (t and t.is_alive()):
            flag.set()
            botao.thread = threading.Thread(target=alvo, daemon=True)
            botao.thread.start()
    barra = tk.Frame(j, bg=FUNDO)
    barra.pack(pady=10)
    botoes = []
    for nome, flag, alvo in (("Microfone", mic_on, ouvir), ("Gestos", cam_on, gestos)):
        b = tk.Button(barra, width=18)
        b.config(command=lambda f=flag, a=alvo, b=b, n=nome: alternar(f, a, b, n))
        b.pack(side="left", padx=6)
        botoes.append((b, flag, nome))

    orbe = tk.Toplevel(j)                      # esfera que segue a mão
    orbe.overrideredirect(True)
    orbe.attributes("-topmost", True, "-alpha", 0.6)
    tk.Canvas(orbe, width=28, height=28, bg=AZUL, highlightthickness=0).pack()
    orbe.withdraw()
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
            elif v:
                orbe.geometry(f"28x28+{v[0] + 20}+{v[1] + 20}")
                orbe.deiconify()
            else:
                orbe.withdraw()
        t, e = time.time(), estado[0]
        ritmo, amp = {"ouvindo": (5, 12), "pensando": (9, 7)}.get(e, (1.5, 3))
        tela.delete("all")
        for i in range(4):
            r = 45 + i * 24 + amp * math.sin(t * ritmo - i)
            tela.create_oval(220 - r, 150 - r, 220 + r, 150 + r, outline=AZUL, width=4 - i)
        tela.create_oval(188, 118, 252, 182, fill=AZUL if e != "parado" else "#155a9c", outline="")
        status.config(text={"ouvindo": "Ouvindo", "pensando": "Processando"}.get(e, 'Diga "Nexus" ou digite'))
        for b, flag, nome in botoes:
            b.config(text=f"{nome}: {'ligado' if flag.is_set() else 'desligado'}")
        j.after(40, quadro)
    quadro()
    j.mainloop()

if __name__ == "__main__":
    interface()
