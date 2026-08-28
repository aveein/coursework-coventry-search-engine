**Comparison: weighting** (k=3, n=180, random_state=42)

| arm | features | ARI | NMI | AMI | homog. | compl. | silhouette |
|---|---|---|---|---|---|---|---|
| TF-IDF | 3149 | 0.185 | 0.191 | 0.182 | 0.190 | 0.191 | 0.007 |
| raw counts (L2) | 3149 | 0.213 | 0.207 | 0.198 | 0.205 | 0.209 | 0.016 |

**Comparison: stemming** (k=3, n=180, random_state=42)

| arm | features | ARI | NMI | AMI | homog. | compl. | silhouette |
|---|---|---|---|---|---|---|---|
| Porter stemming | 3149 | 0.185 | 0.191 | 0.182 | 0.190 | 0.191 | 0.007 |
| no stemming | 4029 | 0.060 | 0.171 | 0.160 | 0.144 | 0.210 | 0.005 |
| WordNet lemmatisation | 3285 | 0.196 | 0.202 | 0.194 | 0.201 | 0.203 | 0.007 |

**Comparison: lsa** (k=3, n=180, random_state=42)

| arm | features | ARI | NMI | AMI | homog. | compl. | silhouette |
|---|---|---|---|---|---|---|---|
| TF-IDF (full space) | 3149 | 0.185 | 0.191 | 0.182 | 0.190 | 0.191 | 0.007 |
| TF-IDF + LSA | 3149 | 0.207 | 0.212 | 0.204 | 0.202 | 0.224 | 0.022 |

**Comparison: algorithm** (k=3, n=180, random_state=42)

| arm | features | ARI | NMI | AMI | homog. | compl. | silhouette |
|---|---|---|---|---|---|---|---|
| k-means | 3149 | 0.185 | 0.191 | 0.182 | 0.190 | 0.191 | 0.007 |
| agglomerative (cosine, average) | 3149 | 0.000 | 0.020 | -0.001 | 0.012 | 0.058 | 0.013 |
