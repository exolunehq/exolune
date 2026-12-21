# This file owns the dialogue, decisions, checkpoints and order of events.
story releve
version 1
title La relève
route retour_lune
start matin

scene matin
notice La relève · Un vol pour la Lune
say Bonjour. Tu as la matinée libre. Huit personnes attendent à l’aire 43 pour prendre la relève sur la première lune. Tu veux les emmener ?
goal Transport facultatif en V9, de l’aire 43 à l’aire 1 de la première lune. Tu peux aussi partir te promener.
choice accept quai J’accepte
choice defer plus_tard Plus tard
choice decline libre Je refuse

scene plus_tard
notice La relève · En attente
say Je te laisse le temps. Tu pourras reprendre le vol dans ton programme.
goal Offre en attente. L’équipe doit rejoindre la première lune depuis l’aire 43.
choice accept quai J’accepte
choice decline libre Je refuse

scene libre
notice Journée libre
say D’accord. Je te laisse profiter de la matinée.
goal Tu as décliné le transport. Le reste de la journée t’appartient.
end

scene quai
notice Rejoins la V9 · Aire 43
say Je confirme le vol. Rejoins la V9 à l’aire 43. L’équipe attendra que tu sois aux commandes.
goal Rejoins la V9 à pied. Monte par la passerelle, ouvre la porte et installe-toi au poste de pilotage avec E.
on transport_ready embarquement

scene embarquement
resume quai
notice Appelle l’équipe à bord
say Tout le monde est là. Tu peux lancer l’embarquement ou me demander de piloter jusqu’à l’aire 1.
goal Suis la liste de départ sur l’écran de navigation. Pour le vol automatique, dis « Emmène-nous à destination de la mission et pose-toi ».
on departed montee

scene montee
resume quai
notice En route · Première lune
say La relève est à bord. Cap sur la première lune, aire 1.
goal Pilote la V9 ou confie le vol au guidage. La destination est l’aire 1 de la première lune.
on beyond_atmosphere demande
on landed arrivee
on delivered fin

scene demande
resume quai
notice Une demande de la botaniste
say La botaniste, au hublot, quitte Exolune pour la première fois. Elle demande si on peut regarder la planète ensemble. Tu as un instant ?
goal Tu peux prendre un moment ou poursuivre le trajet. Le guidage reste inchangé.
choice share regard Prenons un moment
choice continue traversee On continue
on landed arrivee
on delivered fin

scene regard
resume quai
notice Regarde Exolune · Tab puis souris
say Le vol continue. Regarde vers Exolune quelques secondes. Je vous laisse admirer la vue.
goal Le trajet continue sans aucune pause ni ordre de reprise. Regarde vers Exolune pendant deux secondes. Tab passe en vue extérieure. En pilotage manuel, maintiens le bouton droit pour regarder autour de toi.
choice continue traversee On continue
on home_in_view souvenir
on landed arrivee
on delivered fin

scene souvenir
resume quai
notice Le message de la botaniste
say Elle dit qu’elle cherchait la serre où elle a grandi. Elle ne s’attendait pas à ce qu’un continent entier tienne dans le hublot. Elle te remercie.
goal Vous avez regardé Exolune ensemble. Prochaine étape, poser la V9 sur l’aire 1.
on landed arrivee_souvenir
on delivered fin_souvenir

scene traversee
resume quai
notice Première lune · Aire 1
say Entendu. On poursuit vers l’aire 1.
goal Pose la V9 sur l’aire 1 de la première lune.
on landed arrivee
on delivered fin

scene arrivee
resume quai
notice Au sol · Ouvre la passerelle
say On est sur l’aire 1. Tu peux déployer la passerelle.
goal Déploie la passerelle avec 5 une fois la V9 posée sur l’aire 1.
on departed traversee
on delivered fin

scene arrivee_souvenir
resume quai
notice Au sol · Ouvre la passerelle
say On est sur l’aire 1. Tu peux déployer la passerelle.
goal Déploie la passerelle avec 5 une fois la V9 posée sur l’aire 1.
on departed souvenir
on delivered fin_souvenir

scene fin
notice La relève · Vol accompli
say Passerelle déployée. La relève est arrivée. Merci pour le vol.
goal Les huit membres de la relève sont arrivés sur la première lune.
end

scene fin_souvenir
notice La relève · Vol accompli
say La relève est arrivée. La botaniste veut savoir de quel côté de la base elle pourra revoir Exolune.
goal La relève est arrivée. La botaniste garde le souvenir de votre regard sur Exolune.
end
