# Desafio do Ciclo 1 — AccountingAgent

**Curso:** Engenharia de Agentes de IA em Produção — I2A2, turma piloto 2026.2
**Aluno:** Renan Bezerra dos Santos
**Ciclo:** 1 — Fundamentos de Agentes
**Entrega:** relatório + evidência de execução + link do repositório

## 1. O que o agente faz

Recebe um documento fiscal em JSON (no exemplo, uma nota de serviço de internet dedicada de
R$ 11.800,00), descobre sozinho as contas contábeis corretas no plano de contas da
empresa, registra o lançamento e — por estar acima do limite de aprovação da política
interna (R$ 10.000,00) — para e pede aprovação humana antes de efetivar.

## 2. Arquitetura do loop

O agente não é um prompt: é um loop com estado.

1. **Perceber** — o documento e a instrução entram como mensagens iniciais.
2. **Raciocinar** — o modelo recebe o histórico completo e o schema das 5 ferramentas e
   escolhe a próxima ação (uma ou mais chamadas de ferramenta).
3. **Agir** — a ferramenta é executada contra a razão contábil real (estado em memória).
4. **Observar** — o resultado (inclusive erros de negócio) volta como mensagem `tool`,
   e o modelo decide o próximo passo.

Condições de parada: `finalizar` aceito pela ferramenta, limite de 12 iterações, 3 erros
seguidos ou erro fatal da API.

## 3. Ferramentas

- `consultar_plano_de_contas(termo)`
- `registrar_lancamento(data, conta_debito, conta_credito, valor, historico)`
- `aprovar_lancamento(lancamento_id, aprovador)`
- `consultar_saldo(conta)`
- `finalizar(resumo)`

## 4. Guardas que não dependem do modelo

Conta sintética é recusada; débito ≠ crédito; valor > 0; data ISO; lançamento acima de
R$ 10.000 fica `aguardando_aprovacao` e não entra no total efetivado; `finalizar` é
recusado com pendência em aberto ou sem nenhum lançamento.

## 5. Resultado da execução real

Execução em 30/12/2026 com modelo real servido pela NVIDIA NIM
(`nvidia/nemotron-3.5-lightning-30b-a3b`, endpoint `https://integrate.api.nvidia.com/v1`),
documento `data/operacao_exemplo.json`.

- Motivo de encerramento: `concluido`
- Iterações: 4 (limite de 12)
- Ferramentas chamadas: `consultar_plano_de_contas` (2x), `registrar_lancamento` (1x),
  `finalizar` (1x)
- Lançamentos: 1 efetivado, 0 pendentes — D 4.1.2 Internet e telefonia / C 2.1.1
  Fornecedores nacionais, R$ 11.800,00, data 2026-12-28, NF de serviço 000123
  (Nuvem Fibra Telecom LTDA)
- Aprovação humana: o lançamento passou do limite de R$ 10.000,00, o loop parou e pediu
  aprovação no terminal (`Aprovar este lancamento? [s/N]`). A aprovação foi dada naquele
  momento, durante a execução, e o lançamento seguiu como `aprovado`. Quem conduziu a
  execução e respondeu ao prompt foi o operador no terminal; o campo `aprovado_por` do
  lançamento registra o titular da conta, Renan Bezerra dos Santos.
- Trilha: 11 eventos, 8.579 tokens, 28,9 s de execução

## 6. Evidência

`evidence/execucao.jsonl` — 1 evento JSON por passo (pensamento, ferramenta, parada, fim),
com argumentos, resultados e snapshots do estado. Permite reconstruir cada decisão.

## 7. Como rodar

```bash
cp .env.example .env   # chave do provedor compatível com OpenAI
set -a; source .env; set +a
python3 -m accounting_agent.cli --documento data/operacao_exemplo.json \
  --evidencia evidence/execucao.jsonl --relatorio evidence/relatorio.json --aprovacao-interativa
```

## 8. Repositório

https://github.com/renan-b-eth/accounting-agent (público)

A evidência da execução real está versionada em `evidence/execucao.jsonl`, junto com o
resumo em `evidence/relatorio.json`.
