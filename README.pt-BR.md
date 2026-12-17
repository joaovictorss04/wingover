# Wingover

**Assistente de IA open source para Windows, com voz e visão da tela.** Fale com o computador em português ou inglês:
o Wingover escuta, olha a janela em que você está trabalhando, responde em voz alta e, com a sua permissão, clica,
digita e organiza coisas para você. Funciona em modo totalmente **local** (sem nuvem e sem custo de API),
**híbrido** ou **nuvem**.

> O Wingover é um projeto independente da comunidade. **Não** é afiliado, endossado nem uma versão do Skydive da
> OpenAI, do ChatGPT ou do projeto Freefall. Ele se inspirou na descrição pública desses produtos e foi projetado do
> zero para o Windows. Veja [docs/research/REPORT.md](docs/research/REPORT.md).

**Status: prévia v0.1 (pré-alfa).** Funciona de ponta a ponta na máquina de desenvolvimento com um modelo local (veja
os [resultados dos testes](docs/benchmarks/README.md)), mas ainda tem arestas. Leia o [SECURITY.md](SECURITY.md) antes
de deixá-lo operar o seu computador.

## O que ele faz

* **Voz de entrada e de saída.** Silero VAD + faster-whisper (local, GPU ou CPU) ou transcrição na nuvem; respostas
  faladas com as vozes pt-BR do Windows (Maria, Daniel) ou uma voz da nuvem. Fale enquanto ele fala para interromper.
* **Enxerga a tela do jeito certo.** Lê primeiro a árvore de acessibilidade do Windows (UI Automation: rápida, precisa
  e barata) e só acrescenta captura de tela com marcações numeradas ou OCR do Windows quando necessário. A própria
  janela do Wingover fica fora das capturas.
* **Age e confere.** Abre apps, foca janelas, clica em elementos, digita, usa atalhos, rola, arrasta, gerencia arquivos
  dentro das pastas que você liberar, busca páginas da web — e verifica se cada ação teve o efeito esperado.
* **Seguro por padrão.** Tudo o que ele lê na tela é tratado como dado, nunca como ordem. Ações de risco exigem a sua
  aprovação explícita (botão ou "sim"/"não"); senhas, pagamentos e ferramentas de administrador são bloqueados. Há um
  botão e um atalho global de parada de emergência.
* **Qualquer modelo.** OpenAI, Anthropic, Google Gemini, OpenRouter, Ollama, LM Studio, llama.cpp — por função
  (conversa, ferramentas, visão, raciocínio, tempo real). No modo nuvem há suporte à OpenAI Realtime (voz para voz).
* **Janela flutuante** com 10 estados animados (ocioso, ouvindo, pensando, observando, planejando, executando,
  falando, aguardando, pausado, erro), legendas ao vivo, histórico de ações, cartões de aprovação, painel de uso e
  custo, ícone na bandeja e configurações.

## Requisitos

* Windows 10 2004+ ou Windows 11, x64. Python 3.12. Microfone e caixas de som ou fone.
* IA local (opcional): GPU NVIDIA/AMD/Intel com ≥ 8 GB de VRAM para um modelo de visão como o Qwen3-VL-8B (testado
  numa RTX 3060 de 12 GB). Só com CPU a parte de voz funciona bem, mas o modelo do agente fica lento.
* IA na nuvem (opcional): a sua própria chave de API. O Wingover nunca usa o login da sua *assinatura* do
  ChatGPT/Claude/Gemini — isso violaria os termos desses serviços.

## Início rápido

```powershell
git clone https://github.com/joaovictorss04/wingover
cd wingover
uv sync --extra local-stt --extra gpu      # tire "--extra gpu" se não tiver GPU NVIDIA
uv run python scripts/fetch_models.py --whisper small
uv run wingover config init --mode local   # ou: --mode hybrid / --mode cloud
uv run wingover doctor
uv run wingover
```

O **modo local** espera um servidor compatível com a API da OpenAI. Exemplo com o
[llama.cpp](https://github.com/ggml-org/llama.cpp) (baixe uma release oficial e confira o SHA256) e o GGUF oficial do
[Qwen3-VL-8B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct-GGUF) (Apache-2.0):

```powershell
llama-server --host 127.0.0.1 --port 8080 -m Qwen3VL-8B-Instruct-Q4_K_M.gguf `
  --mmproj mmproj-Qwen3VL-8B-Instruct-Q8_0.gguf -ngl 99 -c 24576 -np 1 -b 2048 -ub 2048 -fa on --jinja
```

Ou deixe o Wingover ligar e desligar o servidor sozinho (sem serviço em segundo plano):

```powershell
.\scripts\start-local.ps1 -LlamaServer <pasta>\llama-server.exe -Model <pasta>\Qwen3VL-8B-Instruct-Q4_K_M.gguf `
  -MmProj <pasta>\mmproj-Qwen3VL-8B-Instruct-Q8_0.gguf
```

Ollama e LM Studio também funcionam (Configurações → Modelos). **Nuvem/híbrido**: guarde a chave uma vez
(`uv run wingover keys set openai`) — ela vai para o Gerenciador de Credenciais do Windows, nunca para um arquivo.

Outros comandos: `wingover run "abra o bloco de notas"` (só texto, mostra cada ação), `wingover observe` (o que o
agente enxerga), `wingover say "olá"`, `wingover config show`.

## Atalhos padrão

| Ação | Teclas |
|---|---|
| Ligar/desligar microfone | `Ctrl+Alt+Espaço` |
| **Parada de emergência** (cancela tudo, solta teclas e mouse) | `Ctrl+Alt+Backspace` |
| Pausar/retomar | `Ctrl+Alt+P` |
| Mostrar/ocultar a janela | `Ctrl+Alt+W` |

Dizer **"pare"**, **"para"**, **"cancela"** ou **"stop"** também interrompe a tarefa atual.

## Custos (estimativas, dezembro de 2026)

O modo local só custa energia elétrica. O híbrido (voz local + modelo pequeno na nuvem) fica tipicamente em
**US$ 0,05–0,25 por hora de uso ativo** (≈ R$ 0,29–1,45); tempo real contínuo na nuvem com quadros de vídeo pode custar
**US$ 10–35 por hora**. Detalhes, fórmulas e valores em reais: [docs/research/providers-costs.md](docs/research/providers-costs.md)
e `uv run python scripts/cost_model.py`. O Wingover mostra o custo acumulado e respeita um orçamento diário.

## Privacidade

Sem telemetria. Áudio e capturas de tela ficam só na memória, a menos que você os envie a um modelo de nuvem que
configurou. Os logs são mascarados (chaves, e-mails, CPF/CNPJ, cartões, caminhos com nome de usuário) e o histórico de
conversa vem **desligado**. No modo nuvem, o que você fala e o conteúdo relevante da tela vão para o provedor escolhido,
sob os termos dele.

## Licença

[Apache License 2.0](LICENSE). Componentes de terceiros: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
