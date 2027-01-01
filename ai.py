import requests
import json
import sys


def generate_ai_response(prompt, model_host='192.168.0.217', port=11434, model='Llama3.2:1b', max_tokens=300, timeout=30):
    """Call an Ollama-compatible HTTP API and return a text response.

    Attempts a simple JSON POST to /api/generate. If the response is JSON,
    it will try to extract a text result; otherwise it returns raw text.
    """
    url = f'http://{model_host}:{port}/api/generate'
    payload = {
        'model': model,
        'prompt': prompt,
        'max_tokens': max_tokens,
        'temperature': 0.9,
    }
    headers = {'Content-Type': 'application/json'}
    try:
        # request with streaming enabled to support NDJSON/event streams
        r = requests.post(url, json=payload, headers=headers, timeout=timeout, stream=True)
    except requests.RequestException as e:
        return {'error': f'Request failed: {e}'}

    if r.status_code != 200:
        # return status and any text body for debugging
        return {'error': f'status {r.status_code}', 'body': r.text}

    # If the server returned a short non-streaming JSON, try to parse it
    content_type = r.headers.get('Content-Type', '')
    if 'application/json' in content_type and not getattr(r, 'raw', None):
        try:
            data = r.json()
            if isinstance(data, dict):
                for key in ('response', 'text', 'result'):
                    if key in data and isinstance(data[key], str):
                        return {'response': data[key]}
                if 'choices' in data and isinstance(data['choices'], list) and data['choices']:
                    first = data['choices'][0]
                    if isinstance(first, dict):
                        if 'text' in first:
                            return {'response': first['text']}
                        if 'message' in first and isinstance(first['message'], dict) and 'content' in first['message']:
                            return {'response': first['message']['content']}
                return {'response': json.dumps(data)}
        except Exception:
            # fall through to streaming/text handling
            pass

    # Handle streaming newline-delimited JSON (NDJSON) or concatenated JSON lines
    parts = []
    try:
        for raw_line in r.iter_lines(decode_unicode=True):
            if not raw_line:
                continue
            line = raw_line.strip()
            # line may contain multiple JSON objects concatenated; try to parse each
            try:
                obj = json.loads(line)
            except Exception:
                # try to recover by splitting on '}{' boundary
                objs = []
                if '}{' in line:
                    chunks = line.replace('}{', '}\n{').splitlines()
                    for ch in chunks:
                        ch = ch.strip()
                        if not ch:
                            continue
                        try:
                            objs.append(json.loads(ch))
                        except Exception:
                            continue
                if objs:
                    for o in objs:
                        resp = o.get('response') or o.get('text') or o.get('result')
                        if isinstance(resp, str):
                            parts.append(resp)
                    # check done flag
                    if any(o.get('done') for o in objs):
                        break
                    continue
                # if we couldn't parse, append raw line
                parts.append(line)
                continue

            # parsed a single JSON object
            resp = obj.get('response') or obj.get('text') or obj.get('result')
            if isinstance(resp, str):
                parts.append(resp)
            # stop if done
            if obj.get('done'):
                break
    except requests.RequestException as e:
        return {'error': f'streaming request failed: {e}'}

    if parts:
        return {'response': ''.join(parts)}

    # fallback: return whatever text body exists
    try:
        text = r.text
        return {'response': text}
    except Exception:
        return {'error': 'No response content'}





if __name__ == '__main__':
    # simple local test calling the remote model (requires network access)
    p = "Say hello and summarize in one sentence."
    print(generate_ai_response(p))
