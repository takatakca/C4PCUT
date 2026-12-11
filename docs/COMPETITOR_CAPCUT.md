# Analyse d'un concurrent direct : CapCut (2026-12-09)

CapCut (ByteDance) est la référence choisie par le propriétaire pour C4PCUT (`docs/PRICING.md`, direction du 2026-11-26). Sources consultées par recherche web le 2026-12-09 ; les prix de CapCut varient par pays, appareil et promotion, et **le prix canadien n'a pas été revérifié aujourd'hui**.

## Offre et prix de CapCut

| Plan | Prix rapporté | Contenu rapporté | Source |
|---|---|---|---|
| Free | 0 | Montage de base et modèles ; outils IA avec plafonds d'usage | bigvu.tv (vérifié 2026-11-03), vidpros.com |
| Standard | ~9,99 USD/mois | Export plafonné à 1080p, outils IA de base (effets, réduction de bruit, niveau sonore) | pixflow.net, capcut.com/help |
| Pro | 19,99 USD/mois ou 179,99 USD/an (web US) | 1 200 crédits IA/mois, 1 To de stockage, sous-titres automatiques, suivi caméra, avatars IA, images et vidéos générées, 4K | bigvu.tv (page capcut.com/pricing vue le 2026-11-03), capcut.com/help |
| Ultra | 79 USD/mois (web US) | 8 645 crédits IA/mois | bigvu.tv (2026-11-03) |
| Teams | 107,50 USD/siège/an (web US) | Modèles d'équipe, bibliothèque de marque | bigvu.tv (2026-10-26) |

- CapCut a restructuré ses plans le 2026-03-25 : l'ancien prix « Pro » est devenu « Standard », et Pro a augmenté (capcut.com/help/pricing-change).
- Les sous-titres automatiques, autrefois gratuits, sont maintenant présentés par CapCut comme une fonction Pro (capcut.com/help/capcut-standard-vs-pro).
- **Écart à trancher par Matt :** `docs/PRICING.md` retient 13,49 CAD (Standard) et 27,99 CAD (Pro) d'après l'App Store canadien du 2026-11-26. Les sources web d'aujourd'hui donnent seulement des prix US et confirment l'existence d'un palier Ultra et d'un prix annuel que `docs/PRICING.md` ne couvre pas. Des sources tierces plus anciennes citent encore 7,99 USD : elles datent d'avant la restructuration.

## Comparaison fonctionnelle (état vérifié de C4PCUT sur la branche `feat/cross-dissolve`)

| Capacité | CapCut | C4PCUT |
|---|---|---|
| Plateformes | Mobile, bureau, web, projets dans le nuage | Web seulement, auto-hébergé, aucune instance en ligne |
| Multipiste | Pistes vidéo/audio libres | 1 piste vidéo de base + 4 overlays vidéo + PiP + logo + 4 pistes audio (testé) |
| Transitions | Grande bibliothèque, par coupe | 4 modes (coupe, fondu au noir, au blanc, fondu enchaîné), réglables par coupe depuis le 2026-12-11 (testé) |
| Sous-titres | Automatiques (Pro), styles animés | Import SRT, incrustation 3 styles (testé) ; Whisper local optionnel, **jamais vérifié avec un vrai modèle** |
| IA | Avatars, génération image/vidéo, suivi, détourage | Plan de montage par préréglages ou Ollama local (**inférence réelle non vérifiée**), clipper heuristique ; aucune IA générative |
| Modèles, stock, effets | Très large catalogue, lié à TikTok | Aucun catalogue ; 5 effets, 3 styles de titres |
| Export | Jusqu'à 4K (Pro) | Jusqu'à 4K, limité à 60 s en 4K et 120 s en QHD ; performance haute résolution non mesurée |
| Collaboration | Espaces d'équipe | Espaces privés isolés (8 max), pas de travail simultané |
| Données | Nuage du fournisseur | Média et projets restent sur le serveur du propriétaire ; aucun service payant ni clé API |

## Lecture

- **Où C4PCUT ne peut pas rivaliser à court terme :** applications mobiles, catalogue de modèles/effets/musique, IA générative. Ce sont des investissements de contenu et d'infrastructure, pas des fonctionnalités ponctuelles.
- **Angles réalistes :** (1) confidentialité et hébergement au Québec/Canada, données chez le propriétaire ; (2) intégration à TAKATAK Studio (identité, plans, pack créatif) ; (3) sous-titres automatiques inclus dès un palier bas, puisque CapCut les a déplacés vers Pro — à condition de provisionner et valider Whisper ; (4) prix prévisible sans système de crédits IA.
- **Risque de la politique « même prix que CapCut » :** à prix égal, l'offre de C4PCUT est aujourd'hui nettement plus réduite. Décision commerciale du propriétaire ; aucune valeur n'est modifiée ici.
- **Écarts fonctionnels les plus visibles pour un utilisateur venant de CapCut :** sous-titres automatiques réellement opérationnels, bibliothèque de transitions et d'effets. Depuis l'analyse initiale : transitions par coupe ajoutées (branche `feat/per-cut-transitions`) et lecture du MP4 rendu dans l'éditeur (PR nº 39) ; fondu audio optionnel et aperçu approximatif du fondu dans le moniteur ajoutés le 2026-12-11 (branche `feat/known-limits`).

— Taktak
