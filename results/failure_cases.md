# Failure cases

## 1. Routing error: P1, clean condition

- **Question:** Which American comedian born on March 21, 1962, appeared in the movie "Sleepless in Seattle?"
- **Gold answer:** Rosie O'Donnell
- **Model answer:** unknown  (F1 0.00)
- **Route:** fallback → generated from **web**
- **Gold passages:** Rosie O'Donnell, Sleepless in Seattle
- **First retrieval:** Sleepless in Seattle, Shaheed Woods, Tim Bedore, Ted Danson, Jonathan Routh

Grader output:
```
1. Relevance: Not met, because none of the passages mention the American comedian born on March 21, 1962.
2. Coverage: Not met, the birth date and identity of the specific comedian are missing.
3. Sufficiency: Not met, a careful reader cannot identify the correct comedian from the provided text.

ROUTE: FALLBACK
```

## 2. Wrong answer despite gold evidence: P1, clean condition

- **Question:** SWX Right Now airs on the station that broadcasts on what channel in Billings, Montana?
- **Gold answer:** 8
- **Model answer:** channel 11  (F1 0.00)
- **Route:** accept → generated from **local**
- **Gold passages:** KULR-TV, SWX Right Now
- **First retrieval:** SWX Right Now, KXMD-TV, KULR-TV, KCTR-FM, KEWF

Grader output:
```
1. Relevance: Met, as passage [1] discusses SWX Right Now and Billings' KULR, and passage [3] discusses KULR-TV in Billings, Montana.
2. Coverage: Met, as passage [1] identifies that SWX Right Now airs on Billings' KULR, and passage [3] states that KULR-TV broadcasts on channel 11 in Billings, Montana.
3. Sufficiency: Met, because a careful reader can combine the information from passages [1] and [3] to determine that SWX Right Now airs on KULR, which broadcasts on channel 11 in Billings, Montana.

ROUTE: ACCEPT
```

## 3. Routing error: P2, clean condition

- **Question:** Jalen Jones plays basketball for an NBA team that plays their home games in what arena?
- **Gold answer:** Smoothie King Center
- **Model answer:** unknown  (F1 0.00)
- **Route:** rewrite → rewrite → generated from **web**
- **Gold passages:** Jalen Jones, New Orleans Pelicans
- **First retrieval:** Jalen Jones, Tyus Jones, George T. Johnson, Terrance Ferguson, Mookie Blaylock

Grader output:
```
{
  "relevance": "partial",
  "evidence": "Jalen Jones (born May 27, 1993) is an American professional basketball player for the New Orleans Pelicans of the National Basketball Association (NBA).",
  "sufficiency": "insufficient",
  "route": "rewrite"
}
```

Grader output:
```
```json
{
  "relevance": "partial",
  "evidence": "Jalen Jones (born May 27, 1993) is an American professional basketball player for the New Orleans Pelicans of the National Basketball Association (NBA).",
  "sufficiency": "insufficient",
  "route": "rewrite"
}
```
```

## 4. Wrong answer despite gold evidence: P2, clean condition

- **Question:** Who was the great grandfather of Franklin Seaver Pratt's wife?
- **Gold answer:** Kalokuokamaile
- **Model answer:** unknown  (F1 0.00)
- **Route:** accept → generated from **local**
- **Gold passages:** Elizabeth Kekaaniau, Franklin Seaver Pratt
- **First retrieval:** Franklin Seaver Pratt, Elizabeth Kekaaniau, Grand Duke Vladimir Alexandrovich of Russia, Grand Duke Alexander Alexandrovich of Russia, Ingerman, Count of Hesbaye

Grader output:
```
```json
{
  "relevance": "high",
  "evidence": "He married Elizabeth Kekaʻaniau Laʻanui... being a great granddaughter of Kalokuokamaile",
  "sufficiency": "sufficient",
  "route": "accept"
}
```
```

## 5. Routing error: P2, clean condition

- **Question:**  What type of television show did Dylan Everett star in, in 2015?
- **Gold answer:** American-Canadian mystery-drama
- **Model answer:** Open Heart  (F1 0.00)
- **Route:** rewrite → rewrite → generated from **web**
- **Gold passages:** Dylan Everett, Open Heart (TV series)
- **First retrieval:** Dylan Everett, Wingin' It, Lee Donghae, Meshach Taylor, Gay Byrne

Grader output:
```
```json
{
  "relevance": "partial",
  "evidence": "\"Open Heart\" (2015)",
  "sufficiency": "insufficient",
  "route": "rewrite"
}
```
```

Grader output:
```
```json
{
  "relevance": "partial",
  "evidence": "\"Open Heart\" (2015)",
  "sufficiency": "insufficient",
  "route": "rewrite"
}
```
```
