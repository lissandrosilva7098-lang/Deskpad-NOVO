# DeskPad 1.77, candidato de atualização

Escopo: atualização, backup e entrega do mouse ao jogo. O código do Gamer Bridge, a Biblioteca, o Nexus e os demais controles não foram redesenhados. A branch de validação não substitui a release estável.

## Atualização
- A 1.76 precisa receber o APK completo uma última vez para adquirir o novo atualizador.
- Nas seguintes, o app procura `DeskPad-from-<versionCode>.dpdelta` da versão instalada. Reconstrói o APK assinado, confere integridade, package, código e certificado; o instalador não recebe arquivos que falhem nessas verificações.
- Builds sem delta compatível ou com delta falho continuam oferecendo APK completo. O CI só mantém o delta se for significativamente menor.
- O Gamer Bridge permanece como APK separado. O CI verifica que os dois têm o mesmo certificado e que ele é o da edição estável já publicada; não publique um par com uma chave nova por engano.

## Backup
- O formato 2 inclui preferências, itens da Biblioteca, capas/fundos personalizados e histórico de jogo. Backups v1 continuam aceitos.
- Dados que o ZIP não traz são mantidos. Senhas, chaves, sessões de conta, memória/conversas do Nexus, mídia e jogos baixados não são exportados. O ZIP não é criptografado; guarde-o em local privado.
- Salve um novo backup antes de testar uma reinstalação. Reabra o DeskPad após importar, para recarregar as configurações em memória.

## Mouse
- A troca deixa de confirmar sucesso antes de conferir a janela/display em foco. Não confunde foco com captura do mouse pelo jogo. Falha/timeout devolve o cursor ao DeskPad.
- Teste físico pendente: NOVA e um jogo no executor de PC, no monitor HDMI do RedMagic, alternando Win+M, mira sem clique, menus, Win+D e retorno. Não use apps bancários para testar o mecanismo de foco.
