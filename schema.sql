CREATE TABLE estacao (
  id_estacao INTEGER PRIMARY KEY,
  nome TEXT NOT NULL,
  latitude DOUBLE PRECISION,
  longitude DOUBLE PRECISION
);
CREATE TABLE leitura (
  id_leitura BIGSERIAL PRIMARY KEY,
  id_estacao INTEGER NOT NULL REFERENCES estacao(id_estacao),
  feed TEXT NOT NULL,
  origem_id TEXT NOT NULL,
  valor DOUBLE PRECISION NOT NULL,
  data_hora TIMESTAMPTZ NOT NULL,
  UNIQUE(feed, origem_id)
);
