import assert from "node:assert/strict"; // Módulo nativo de asserções estritas do Node.js
import test from "node:test"; // Runner de testes nativo do Node.js

import { DEFAULT_FLAGS, evaluateAppFlags, GET } from "./flags.ts"; // Importa constantes, função de avaliação e handler HTTP

test("GET /api/flags returns fallback defaults and no-store when OIDC/FLAGS are absent", async () => {
  // Guarda valores anteriores das variáveis de ambiente para restaurar depois do teste
  const prevFlags = process.env.FLAGS;
  const prevOidc = process.env.VERCEL_OIDC_TOKEN;

  // Simula ausência de configuração/token OIDC no ambiente atual
  delete process.env.FLAGS;
  delete process.env.VERCEL_OIDC_TOKEN;

  try {
    // Dispara uma requisição GET simulada para /api/flags
    const response = await GET(new Request("http://localhost:3000/api/flags"));

    // Valida status HTTP 200 e desabilitação de cache
    assert.equal(response.status, 200);
    assert.equal(response.headers.get("cache-control"), "no-store");

    // Valida corpo JSON retornado com flags padrão e origem "fallback"
    const body = await response.json();
    assert.deepEqual(body, {
      flags: {
        "publications-page": true,
        "food-donation-email": true,
        "asaas-pix-enabled": true,
      },
      source: "fallback",
    });
  } finally {
    // Restaura o ambiente original mesmo se alguma asserção falhar (evita efeito colateral entre testes)
    if (prevFlags !== undefined) process.env.FLAGS = prevFlags;
    if (prevOidc !== undefined) process.env.VERCEL_OIDC_TOKEN = prevOidc;
  }
});

test("evaluateAppFlags returns vercel-flags values when remote evaluation succeeds", async () => {
  // Cria um mock do cliente remoto que simula resposta bem-sucedida do bulkEvaluate
  const mockClient = {
    async bulkEvaluate() {
      return {
        "publications-page": { value: false, reason: "static" },
        "food-donation-email": { value: true, reason: "static" },
        "asaas-pix-enabled": { value: false, reason: "rule" },
      };
    },
  };

  // Executa a avaliação usando o cliente simulado
  const result = await evaluateAppFlags(mockClient);

  // Verifica se apenas os valores finais foram mapeados e se a origem é "vercel-flags"
  assert.deepEqual(result, {
    flags: {
      "publications-page": false,
      "food-donation-email": true,
      "asaas-pix-enabled": false,
    },
    source: "vercel-flags",
  });
});

test("evaluateAppFlags falls back to defaults when bulkEvaluate throws", async () => {
  // Cria um mock que simula falha de rede/timeout durante a avaliação remota
  const failingClient = {
    async bulkEvaluate() {
      throw new Error("Network timeout");
    },
  };

  // Executa a avaliação e espera resiliência (fallback sem propagar o erro)
  const result = await evaluateAppFlags(failingClient);

  // Confirma que retorna uma cópia das flags padrão e origem "fallback"
  assert.deepEqual(result, {
    flags: { ...DEFAULT_FLAGS },
    source: "fallback",
  });
});
