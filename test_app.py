import unittest
from unittest.mock import patch
import app as modulo

class TestesAPI(unittest.TestCase):
    def setUp(self):
        self.cliente = modulo.app.test_client()

    def test_validacao(self):
        self.assertEqual(modulo.validar('temperatura', '24.8'), 24.8)
        self.assertIsNone(modulo.validar('temperatura', '150'))
        self.assertIsNone(modulo.validar('umidade', '-3'))
        self.assertIsNone(modulo.validar('temperatura', 'nan'))
        self.assertEqual(modulo.validar('luminosidade', '1'), 1)
        self.assertIsNone(modulo.validar('luminosidade', '0.5'))

    def test_health(self):
        self.assertEqual(self.cliente.get('/api/health').status_code, 200)

    @patch.object(modulo, 'obter_feed')
    def test_estatisticas(self, buscar):
        buscar.return_value = {'leituras': [{'valor': 24.0}, {'valor': 26.0}], 'rejeitados': 1}
        r = self.cliente.get('/api/estatisticas/temperatura')
        self.assertEqual(r.json['media'], 25.0)
        self.assertEqual(r.json['minimo'], 24.0)
        self.assertEqual(r.json['rejeitados'], 1)

    def test_limite(self):
        self.assertEqual(self.cliente.get('/api/historico/temperatura?limite=200').status_code, 400)

if __name__ == '__main__':
    unittest.main()
