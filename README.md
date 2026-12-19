# Licitações abertas do meu CNPJ

Site que se atualiza sozinho todo dia útil às 7h (Brasília), lê as licitações abertas do PNCP,
filtra pelo ramo do seu CNPJ e publica uma página no GitHub Pages, num link fixo.

## Como colocar no ar (uns 10 minutos, grátis)

1. Crie uma conta em github.com (se ainda não tiver) e um repositório novo **público**, por exemplo `licitacoes`.
2. Envie todo o conteúdo desta pasta para o repositório (botão "Add file > Upload files"; mantenha a pasta `.github`).
3. No repositório, vá em **Settings > Pages** e, em "Build and deployment > Source", escolha **GitHub Actions**.
4. Vá na aba **Actions**, abra "Atualizar licitações" e clique em **Run workflow**.
5. Quando ficar verde, seu link fixo será `https://SEU-USUARIO.github.io/licitacoes/`.

Depois disso ele roda sozinho de segunda a sexta. Para atualizar na hora, repita o passo 4.

## Ajustes (config.json)

- `palavras_chave`: o que sua empresa vende ("uniforme", "tinta", "manutenção de ar condicionado"...).
  Se ficar vazio, o programa tenta tirar palavras da atividade (CNAE) do CNPJ.
- `excluir`: palavras que você não quer ver.
- `ufs`: por exemplo `["SP", "MG"]`. Vazio = Brasil todo.
- `valor_min` / `valor_max`: faixa de valor estimado.
- `modalidades`: 4 Concorrência eletrônica, 5 Concorrência presencial, 6 Pregão eletrônico,
  7 Pregão presencial, 8 Dispensa, 12 Credenciamento.

## Observações

- A página é pública (qualquer pessoa com o link vê). Ela mostra só dados públicos do PNCP e o nome da empresa.
- Se o PNCP ficar fora do ar numa execução, o site mantém a versão do dia anterior.
- Prefeituras pequenas que ainda não publicam no PNCP não aparecem.
