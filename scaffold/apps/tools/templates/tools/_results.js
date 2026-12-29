/* Included by the pages of both tools. The server works out the results. */
async function loadResults(url) {
  const body = new URLSearchParams({
    csrf_token: {{ csrf_token() | tojson }},
    answers: JSON.stringify(answers),
  });
  try {
    const response = await fetch(url, { method: 'POST', body });
    if (!response.ok) throw new Error(response.status);
    document.getElementById('results-content').innerHTML = await response.text();
    return true;
  } catch (e) {
    alert({{ _('tools.results.failed') | tojson }});
    return false;
  }
}

function postExport(tool) {
  const form = document.createElement('form');
  form.method = 'POST';
  form.action = '{{ url_for("tools.export_pdf") }}';
  form.style.display = 'none';
  const fields = {
    csrf_token: {{ csrf_token() | tojson }},
    tool,
    answers: JSON.stringify(answers),
  };
  for (const [name, value] of Object.entries(fields)) {
    const field = document.createElement('input');
    field.type = 'hidden';
    field.name = name;
    field.value = value;
    form.appendChild(field);
  }
  document.body.appendChild(form);
  form.submit();
  form.remove();
}
