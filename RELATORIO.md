# Desafio do Ciclo 1 — AccountingAgent

**Curso:** Engenharia de Agentes de IA em Produção — I2A2, turma piloto 2026.2
**Aluno:** Renan Bezerra dos Santos
**Ciclo:** 1 — Fundamentos de Agentes
**Entrega:** relatório + evidência de execução + link do repositório

## 1. O que o agente faz

Recebe um documento fiscal em JSON (no exemplo, uma nota de serviço de link dedicado de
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

_(preenchido com a saída da execução com modelo real: motivo de encerramento, iterações,
lançamentos e decisão humana)_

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

_(link do repositório)_
