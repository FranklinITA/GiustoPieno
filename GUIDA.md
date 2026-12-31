# Pieno Giusto: come metterlo online

Serve un account gratuito su github.com. Meglio farlo dal computer.

1. Su GitHub premi **+**, poi **New repository**. Nome: `pieno-giusto`. Scegli **Public** e premi **Create repository**.
2. Nella pagina nuova apri **Settings**, poi **Pages**. Alla voce **Source** scegli **GitHub Actions**.
3. Torna su **Code** e premi **uploading an existing file**. Estrai lo zip e trascina dentro TUTTO il contenuto, compresa la cartella `.github` (su Mac: Cmd+Maiusc+punto per vederla). Premi **Commit changes**.
4. Apri **Actions** e aspetta la spunta verde.
5. Il sito è su `https://TUONOME.github.io/pieno-giusto/`.

I prezzi si aggiornano da soli ogni giorno. Se un giorno il Ministero non risponde, resta online l'ultima versione buona.

- Se compare una croce rossa: apri il lavoro in **Actions** e premi **Re-run all jobs**.
- `sito/index.html` è la pagina, `aggiorna.py` prepara i prezzi, `.github/workflows/aggiorna.yml` è il timer.
- Non togliere la riga con la fonte in fondo alla pagina: la licenza dei dati la richiede.
