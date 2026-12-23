// What the display and the Studio share: the live connection to Minerva, the HTTP API
// and the Portuguese labels.

export const STATE_LABELS = {
  idle: "em espera",
  listening: "ouvindo",
  thinking: "pensando",
  speaking: "respondendo",
  executing: "executando",
  error: "erro",
  locked: "bloqueado",
};

export const ACTION_LABELS = {
  open_app: "Abrindo programa",
  close_app: "Fechando programa",
  force_close_app: "Forçando fechamento",
  open_url: "Abrindo site",
  open_folder: "Abrindo pasta",
  search_web: "Pesquisando na web",
  search_youtube: "Pesquisando no YouTube",
  weather: "Previsão do tempo",
  tell_time: "Hora e data",
  set_volume: "Volume",
  lock_computer: "Bloqueando o PC",
  open_terminal: "Abrindo terminal",
  open_admin_terminal: "Terminal de administrador",
  run_in_terminal: "Rodando comando",
  open_settings: "Configurações do Windows",
  optimize_pc: "Otimizando o PC",
  security_scan: "Varrendo o PC",
  search_github: "Procurando no GitHub",
  install_github: "Instalando do GitHub",
  create_project: "Criando projeto",
  run_routine: "Rotina",
  free_text: "Pedido livre",
  answer: "Resposta",
  pilot: "Piloto",
  project_task: "Tarefa de projeto",
  project_question: "Pergunta sobre projeto",
  avatar: "Avatar",
};

export function actionLabel(action) {
  return ACTION_LABELS[action] || (action ? action.replaceAll("_", " ") : "");
}

/** Requests that change something carry the header the server demands. */
export async function api(path, { method = "GET", body } = {}) {
  const options = { method, headers: {} };
  if (method !== "GET") options.headers["X-Minerva-Avatar"] = "1";
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `erro ${response.status}`);
  return data;
}

/** The live picture: calls onFrame / onPreset / onLink(connected), reconnecting forever. */
export function connect({ onFrame, onPreset, onLink }) {
  let delay = 500;
  const open = () => {
    const socket = new WebSocket(`ws://${location.host}/ws`);
    socket.onopen = () => { delay = 500; onLink?.(true); };
    socket.onmessage = (event) => {
      const message = JSON.parse(event.data);
      if (message.type === "frame") onFrame?.(message);
      else if (message.type === "preset") onPreset?.(message.preset);
    };
    socket.onclose = () => {
      onLink?.(false);
      setTimeout(open, delay);
      delay = Math.min(delay * 2, 5000);
    };
  };
  open();
}
