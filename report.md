# Отчёт. Сеть и безопасность

## 01–02. Сеть и карта трафика

Без NetworkPolicy достаточно знать DNS сервиса и порт. CoreDNS создаёт записи Service и kubelet настраивает DNS search. Посторонний Pod может прочитать историю audit, его ограждает ingress-политика. Клиент → calc-service:80 → calc:5000 → calc-audit:5000; audit принимает запись и не инициирует соединений. В `app/app.py` отправка audit обёрнута в обработку исключений, вычисление продолжается; для строгого аудита необходима надёжная доставка/буферизация с контролем ошибок. Калькулятор доступен пользователю через внешний вход, audit внутренний ClusterIP.

## 03–04. NetworkPolicy

Default-deny ingress блокирует вход к защищаемым подам. Port-forward может продолжить работу, поскольку kubelet соединяется с подом со стороны узла. Проверка политики — реальный запрос из обычного Pod до и после. `spec.podSelector` выбирает защищаемые Pod, `ingress.from` источники; ошибка в метке источника блокирует законный трафик. Calc публичен, поэтому from не нужен; audit разрешён только calc в том же namespace. Метки меняет субъект с RBAC permissions create/patch/update pods; нужны ограничение прав и admission-политики.

## 05–06. Игра и egress

PodSelector в from без namespaceSelector выбирает только Pod namespace политики. Публичной игре достаточно входящих соединений, egress можно запретить. Отдельный namespace также задаёт область политик, прав и ресурсов. Для калькулятора DNS нужен до соединения с audit по имени; разрешены TCP и UDP 53 к kube-system и TCP 5000 к audit. Ограничение egress сокращает каналы утечки. Tester не выбран политикой egress и сохраняет исходящий доступ.

## 07–09. ServiceAccount и RBAC

Даже токен без прикладных прав даёт злоумышленнику идентичность в API. Его подпись и claims проверяет API-сервер. `automountServiceAccountToken: false` отключает ненужный токен. ServiceAccount — субъект, Role — разрешения get/list pods в demo, RoleBinding — связь; удаление любого компонента лишает доступа или идентичности. ClusterRole имеет кластерный scope и может применяться также через RoleBinding. RBAC хранится в API кластера, проверяется `kubectl auth can-i --as=system:serviceaccount:demo:reader`. Принцип минимальных привилегий — только необходимые права. Если потребуется читать ConfigMap, нужна отдельная SA и Role с get на конкретный ресурс плюс RoleBinding и токен. Отсутствие токена уменьшает поверхность атаки, в том числе при последующем расширении прав.

## 10–11. Security context и PSS

Read-only ФС не даёт писать в слой контейнера, emptyDir предоставляет записываемый /data; для долговечных данных нужен PVC. fsGroup помогает дать доступ к тому процессу с uid/gid 1000. Non-root, запрет escalation, drop ALL и seccomp снижают возможности вредоносного кода и риск выхода из контейнера; read-only ФС сдерживает модификацию файлов. API admission проверяет PSS при создании Pod. Enforce отклоняет, warn выдаёт предупреждение, audit записывает нарушение. Сначала warn/audit позволяют оценить совместимость. Deployment может быть принят, а ReplicaSet не сможет создать новые поды — rollout застрянет.

## 12. Инцидент

| Симптом | Причина | Исправление |
|---|---|---|
| Нет подов калькулятора | неполный securityContext и нет корректного тома | non-root, RuntimeDefault, drop ALL, no escalation, emptyDir |
| Audit не получает записи | policy разрешает app: calc-app вместо calc | app: calc |
| reader получает Forbidden | RoleBinding указывает kube-system | namespace: demo |

Порядок — admission/состояние подов, связность сети, права API. Недоступность подов может вызвать простой, ошибочные права могут также дать незапланированный доступ.

## 13. Безопасная игровая зона

В templates/final настроены restricted namespace, NodePort (80 → 8080), default-deny ingress и egress, только вход на 8080, отключение токена и непривилегированный nginx. Порт контейнера 8080 выбран для запуска без root и capabilities.

## Разминки

1. Короткое имя audit резолвится в своём namespace, FQDN работает из любого namespace при доступной сети; DNS сам по себе не даёт доступа.
2. NetworkPolicy пересчитывается по меткам, Pod пересоздавать не нужно; изменение меток требует разрешений patch/update pods.
3. `can-i --list` показывает права reader, get/list pods разрешены в demo, чтение secrets, удаление pod и доступ к чужим namespace не выданы. Проверять can-i полезно при разработке Role/RoleBinding и диагностике Forbidden.
4. Warn позволяет создавать несовместимые Pod с предупреждениями, enforce отклоняет их. После устранения нарушений можно включить enforce.

## Практические результаты

Испытательный namespace: `k8s-homework-5`. Ниже — фактические команды и их выводы; ненулевой exit означает ошибку или ожидаемый отказ при эксперименте.

```text
$ kubectl create namespace k8s-homework-5
namespace/k8s-homework-5 created
```

Манифест `templates/deployment-v5.yaml`

```text
$ kubectl -n k8s-homework-5 apply -f -
deployment.apps/calc-app created
```

Манифест `templates/service.yaml`

```text
$ kubectl -n k8s-homework-5 apply -f -
service/calc-app created
```

Манифест `templates/audit-service.yaml`

```text
$ kubectl -n k8s-homework-5 apply -f -
service/calc-audit created
```

Манифест `templates/audit-deployment.yaml`

```text
$ kubectl -n k8s-homework-5 apply -f -
deployment.apps/calc-audit created
```

Манифест `templates/tester-pod.yaml`

```text
$ kubectl -n k8s-homework-5 apply -f -
pod/tester created
```

```text
$ kubectl -n k8s-homework-5 rollout status deployment/calc-app --timeout=150s
Waiting for deployment "calc-app" rollout to finish: 0 of 2 updated replicas are available...
Waiting for deployment "calc-app" rollout to finish: 1 of 2 updated replicas are available...
deployment "calc-app" successfully rolled out
```

```text
$ kubectl -n k8s-homework-5 rollout status deployment/calc-audit --timeout=150s
deployment "calc-audit" successfully rolled out
```

```text
$ kubectl -n k8s-homework-5 wait --for=condition=Ready pod/tester --timeout=90s
pod/tester condition met
```

```text
$ kubectl -n k8s-homework-5 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/calc?op=mul&a=6&b=7', timeout=6).read().decode())
{"hostname":"calc-app-d84cc6b96-j94sg","result":42.0}
```

```text
$ kubectl -n k8s-homework-5 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/audit-status', timeout=6).read().decode())
{"audit_url":"http://calc-audit:5000/record","detail":"HTTP 200","hostname":"calc-app-d84cc6b96-j94sg","last_delivery_ok":true}
```

```text
$ kubectl -n k8s-homework-5 exec tester -- curl -sS --max-time 5 http://calc-audit:5000/count
{"count":1,"hostname":"calc-audit-7c8678c76c-xk5nv"}
```

Манифест `templates/np-default-deny.yaml`

```text
$ kubectl -n k8s-homework-5 apply -f -
networkpolicy.networking.k8s.io/default-deny-ingress created
```

```text
$ kubectl -n k8s-homework-5 exec tester -- curl -sS --max-time 5 http://calc-audit:5000/count (exit 28)
curl: (28) Connection timed out after 5001 milliseconds
command terminated with exit code 28
```

Манифест `templates/np-allow-calc.yaml`

```text
$ kubectl -n k8s-homework-5 apply -f -
networkpolicy.networking.k8s.io/allow-calc-ingress created
```

Манифест `templates/np-allow-audit.yaml`

```text
$ kubectl -n k8s-homework-5 apply -f -
networkpolicy.networking.k8s.io/allow-audit-from-calc created
```

```text
$ kubectl -n k8s-homework-5 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/calc?op=mul&a=6&b=7', timeout=6).read().decode())
{"hostname":"calc-app-d84cc6b96-j94sg","result":42.0}
```

```text
$ kubectl -n k8s-homework-5 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/audit-status', timeout=6).read().decode())
{"audit_url":"http://calc-audit:5000/record","detail":"HTTP 200","hostname":"calc-app-d84cc6b96-j94sg","last_delivery_ok":true}
```

```text
$ kubectl -n k8s-homework-5 exec tester -- curl -sS --max-time 5 http://calc-audit:5000/count (exit 28)
curl: (28) Connection timed out after 5002 milliseconds
command terminated with exit code 28
```

Манифест `templates/np-egress-calc.yaml`

```text
$ kubectl -n k8s-homework-5 apply -f -
networkpolicy.networking.k8s.io/calc-egress created
```

```text
$ kubectl -n k8s-homework-5 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/calc?op=mul&a=6&b=7', timeout=6).read().decode())
{"hostname":"calc-app-d84cc6b96-j94sg","result":42.0}
```

```text
$ kubectl -n k8s-homework-5 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/audit-status', timeout=6).read().decode())
{"audit_url":"http://calc-audit:5000/record","detail":"HTTP 200","hostname":"calc-app-d84cc6b96-j94sg","last_delivery_ok":true}
```

```text
$ kubectl -n k8s-homework-5 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://example.com:80/', timeout=6).read().decode()) (exit 1)
Traceback (most recent call last):
  File "/usr/local/lib/python3.12/urllib/request.py", line 1357, in do_open
    h.request(req.get_method(), req.selector, req.data, headers,
  File "/usr/local/lib/python3.12/http/client.py", line 1386, in request
    self._send_request(method, url, body, headers, encode_chunked)
  File "/usr/local/lib/python3.12/http/client.py", line 1432, in _send_request
    self.endheaders(body, encode_chunked=encode_chunked)
  File "/usr/local/lib/python3.12/http/client.py", line 1381, in endheaders
    self._send_output(message_body, encode_chunked=encode_chunked)
  File "/usr/local/lib/python3.12/http/client.py", line 1141, in _send_output
    self.send(msg)
  File "/usr/local/lib/python3.12/http/client.py", line 1085, in send
    self.connect()
  File "/usr/local/lib/python3.12/http/client.py", line 1051, in connect
    self.sock = self._create_connection(
                ^^^^^^^^^^^^^^^^^^^^^^^^
  File "/usr/local/lib/python3.12/socket.py", line 865, in create_connection
    raise exceptions[0]
  File "/usr/local/lib/python3.12/socket.py", line 850, in create_connection
    sock.connect(sa)
TimeoutError: timed out

During handling of the above exception, another exception occurred:

Traceback (most recent call last):
  File "<string>", line 1, in <module>
  File "/usr/local/lib/python3.12/urllib/request.py", line 215, in urlopen
    return opener.open(url, data, timeout)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/usr/local/lib/python3.12/urllib/request.py", line 515, in open
    response = self._open(req, data)
               ^^^^^^^^^^^^^^^^^^^^^
  File "/usr/local/lib/python3.12/urllib/request.py", line 532, in _open
    result = self._call_chain(self.handle_open, protocol, protocol +
             ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/usr/local/lib/python3.12/urllib/request.py", line 492, in _call_chain
    result = func(*args)
             ^^^^^^^^^^^
  File "/usr/local/lib/python3.12/urllib/request.py", line 1386, in http_open
    return self.do_open(http.client.HTTPConnection, req)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/usr/local/lib/python3.12/urllib/request.py", line 1360, in do_open
    raise URLError(err)
urllib.error.URLError: <urlopen error timed out>
command terminated with exit code 1
```

Манифест `templates/sa.yaml`

```text
$ kubectl -n k8s-homework-5 apply -f -
serviceaccount/reader created
```

Манифест `templates/role.yaml`

```text
$ kubectl -n k8s-homework-5 apply -f -
role.rbac.authorization.k8s.io/pod-reader created
```

Манифест `templates/rolebinding.yaml`

```text
$ kubectl -n k8s-homework-5 apply -f -
rolebinding.rbac.authorization.k8s.io/reader-binding created
```

Манифест `templates/api-explorer.yaml`

```text
$ kubectl -n k8s-homework-5 apply -f -
pod/api-explorer created
```

```text
$ kubectl -n k8s-homework-5 wait --for=condition=Ready pod/api-explorer --timeout=90s
pod/api-explorer condition met
```

```text
$ kubectl -n k8s-homework-5 auth can-i list pods --as=system:serviceaccount:k8s-homework-5:reader
yes
```

```text
$ kubectl -n k8s-homework-5 auth can-i get secrets --as=system:serviceaccount:k8s-homework-5:reader (exit 1)
no
```

```text
$ kubectl -n k8s-homework-5 auth can-i --list --as=system:serviceaccount:k8s-homework-5:reader
Resources                                       Non-Resource URLs                      Resource Names   Verbs
selfsubjectreviews.authentication.k8s.io        []                                     []               [create]
selfsubjectaccessreviews.authorization.k8s.io   []                                     []               [create]
selfsubjectrulesreviews.authorization.k8s.io    []                                     []               [create]
pods                                            []                                     []               [get list]
                                                [/.well-known/openid-configuration/]   []               [get]
                                                [/.well-known/openid-configuration]    []               [get]
                                                [/api/*]                               []               [get]
                                                [/api]                                 []               [get]
                                                [/apis/*]                              []               [get]
                                                [/apis]                                []               [get]
                                                [/healthz]                             []               [get]
                                                [/healthz]                             []               [get]
                                                [/livez]                               []               [get]
                                                [/livez]                               []               [get]
                                                [/openapi/*]                           []               [get]
                                                [/openapi]                             []               [get]
                                                [/openid/v1/jwks/]                     []               [get]
                                                [/openid/v1/jwks]                      []               [get]
                                                [/readyz]                              []               [get]
                                                [/readyz]                              []               [get]
                                                [/version/]                            []               [get]
                                                [/version/]                            []               [get]
                                                [/version]                             []               [get]
                                                [/version]                             []               [get]
```

Манифест `templates/deployment-secure.yaml`

```text
$ kubectl -n k8s-homework-5 apply -f -
deployment.apps/calc-app configured
```

```text
$ kubectl -n k8s-homework-5 rollout status deployment/calc-app --timeout=150s
Waiting for deployment "calc-app" rollout to finish: 1 out of 2 new replicas have been updated...
Waiting for deployment "calc-app" rollout to finish: 1 out of 2 new replicas have been updated...
Waiting for deployment "calc-app" rollout to finish: 2 old replicas are pending termination...
Waiting for deployment "calc-app" rollout to finish: 1 old replicas are pending termination...
Waiting for deployment "calc-app" rollout to finish: 1 old replicas are pending termination...
deployment "calc-app" successfully rolled out
```

```text
$ kubectl -n k8s-homework-5 exec deploy/calc-app -- id
uid=1000 gid=1000 groups=1000
```

```text
$ kubectl -n k8s-homework-5 exec deploy/calc-app -- ls /var/run/secrets/kubernetes.io/serviceaccount (exit 2)
ls: cannot access '/var/run/secrets/kubernetes.io/serviceaccount': No such file or directory
command terminated with exit code 2
```

```text
$ kubectl -n k8s-homework-5 exec deploy/calc-app -- touch /root/test (exit 1)
touch: cannot touch '/root/test': Permission denied
command terminated with exit code 1
```

```text
$ kubectl -n k8s-homework-5 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/calc?op=mul&a=7&b=7', timeout=6).read().decode())
{"hostname":"calc-app-6b6b9df89c-r52r5","result":49.0}
```

```text
$ kubectl -n k8s-homework-5 label namespace k8s-homework-5 pod-security.kubernetes.io/enforce=restricted --overwrite
Warning: existing pods in namespace "k8s-homework-5" violate the new PodSecurity enforce level "restricted:latest"
Warning: api-explorer (and 4 other pods): allowPrivilegeEscalation != false, unrestricted capabilities, runAsNonRoot != true, seccompProfile
namespace/k8s-homework-5 labeled
```

Манифест `templates/broken/01-np-audit.yaml`

```text
$ kubectl -n k8s-homework-5 apply -f -
networkpolicy.networking.k8s.io/allow-audit-from-calc configured
```

Манифест `templates/broken/02-rolebinding.yaml`

```text
$ kubectl -n k8s-homework-5 apply -f -
rolebinding.rbac.authorization.k8s.io/reader-binding unchanged
```

Манифест `templates/broken/03-deployment-secure.yaml`

```text
$ kubectl -n k8s-homework-5 apply -f -
deployment.apps/calc-app unchanged
```

```text
$ kubectl -n k8s-homework-5 rollout status deployment/calc-app --timeout=150s
deployment "calc-app" successfully rolled out
```

```text
$ kubectl -n k8s-homework-5 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/audit-status', timeout=6).read().decode())
{"audit_url":"http://calc-audit:5000/record","detail":"HTTP 200","hostname":"calc-app-6b6b9df89c-r52r5","last_delivery_ok":true}
```

```text
$ kubectl -n k8s-homework-5 get pods
NAME                          READY   STATUS        RESTARTS   AGE
api-explorer                  1/1     Running       0          4s
calc-app-6b6b9df89c-cz9hk     1/1     Running       0          2s
calc-app-6b6b9df89c-r52r5     1/1     Running       0          3s
calc-app-d84cc6b96-j94sg      1/1     Terminating   0          35s
calc-app-d84cc6b96-l4q4j      1/1     Terminating   0          35s
calc-audit-7c8678c76c-xk5nv   1/1     Running       0          35s
tester                        1/1     Running       0          35s
```

```text
$ kubectl create namespace k8s-homework-games
namespace/k8s-homework-games created
```

```text
$ kubectl -n k8s-homework-games apply -f -
Warning: resource namespaces/k8s-homework-games is missing the kubectl.kubernetes.io/last-applied-configuration annotation which is required by kubectl apply. kubectl apply should only be used on resources created declaratively by either kubectl create --save-config or kubectl apply. The missing annotation will be patched automatically.
namespace/k8s-homework-games configured
```

```text
$ kubectl -n k8s-homework-games apply -f -
deployment.apps/game-2048 created
```

```text
$ kubectl -n k8s-homework-games apply -f -
service/game-2048 created
```

```text
$ kubectl -n k8s-homework-games apply -f -
networkpolicy.networking.k8s.io/default-deny created
networkpolicy.networking.k8s.io/allow-game created
```

```text
$ kubectl -n k8s-homework-games rollout status deployment/game-2048 --timeout=120s
Waiting for deployment "game-2048" rollout to finish: 0 of 1 updated replicas are available...
deployment "game-2048" successfully rolled out
```

```text
$ kubectl -n k8s-homework-games get pods,svc,networkpolicy
NAME                             READY   STATUS    RESTARTS   AGE
pod/game-2048-656f6d8876-cnvvc   1/1     Running   0          1s

NAME                TYPE       CLUSTER-IP     EXTERNAL-IP   PORT(S)        AGE
service/game-2048   NodePort   10.109.19.42   <none>        80:30642/TCP   1s

NAME                                           POD-SELECTOR    AGE
networkpolicy.networking.k8s.io/allow-game     app=game-2048   1s
networkpolicy.networking.k8s.io/default-deny   <none>          1s
```

```text
$ kubectl -n k8s-homework-games exec deploy/game-2048 -- ls /var/run/secrets/kubernetes.io/serviceaccount (exit 1)
ls: /var/run/secrets/kubernetes.io/serviceaccount: No such file or directory
command terminated with exit code 1
```

```text
$ kubectl -n k8s-homework-games exec deploy/game-2048 -- wget -qO- -T 3 http://calc-audit.k8s-homework-5:5000/count (exit 1)
wget: bad address 'calc-audit.k8s-homework-5:5000'
command terminated with exit code 1
```

```text
$ kubectl -n k8s-homework-games exec deploy/game-2048 -- wget -qO- http://127.0.0.1:8080/
<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <title>2048</title>

  <link href="style/main.css" rel="stylesheet" type="text/css">
  <link rel="shortcut icon" href="favicon.ico">
  <link rel="apple-touch-icon" href="meta/apple-touch-icon.png">
  <link rel="apple-touch-startup-image" href="meta/apple-touch-startup-image-640x1096.png" media="(device-width: 320px) and (device-height: 568px) and (-webkit-device-pixel-ratio: 2)"> <!-- iPhone 5+ -->
  <link rel="apple-touch-startup-image" href="meta/apple-touch-startup-image-640x920.png"  media="(device-width: 320px) and (device-height: 480px) and (-webkit-device-pixel-ratio: 2)"> <!-- iPhone, retina -->
  <meta name="apple-mobile-web-app-capable" content="yes">
  <meta name="apple-mobile-web-app-status-bar-style" content="black">

  <meta name="HandheldFriendly" content="True">
  <meta name="MobileOptimized" content="320">
  <meta name="viewport" content="width=device-width, target-densitydpi=160dpi, initial-scale=1.0, maximum-scale=1, user-scalable=no, minimal-ui">
</head>
<body>
  <div class="container">
    <div class="heading">
      <h1 class="title">2048</h1>
      <div class="scores-container">
        <div class="score-container">0</div>
        <div class="best-container">0</div>
      </div>
    </div>

    <div class="above-game">
      <p class="game-intro">Join the numbers and get to the <strong>2048 tile!</strong></p>
      <a class="restart-button">New Game</a>
    </div>

    <div class="game-container">
      <div class="game-message">
        <p></p>
        <div class="lower">
	        <a class="keep-playing-button">Keep going</a>
          <a class="retry-button">Try again</a>
        </div>
      </div>

      <div class="grid-container">
        <div class="grid-row">
          <div class="grid-cell"></div>
          <div class="grid-cell"></div>
          <div class="grid-cell"></div>
          <div class="grid-cell"></div>
        </div>
        <div class="grid-row">
          <div class="grid-cell"></div>
          <div class="grid-cell"></div>
          <div class="grid-cell"></div>
          <div class="grid-cell"></div>
        </div>
        <div class="grid-row">
          <div class="grid-cell"></div>
          <div class="grid-cell"></div>
          <div class="grid-cell"></div>
          <div class="grid-cell"></div>
        </div>
        <div class="grid-row">
          <div class="grid-cell"></div>
          <div class="grid-cell"></div>
          <div class="grid-cell"></div>
          <div class="grid-cell"></div>
        </div>
      </div>

      <div class="tile-container">

      </div>
    </div>

    <p class="game-explanation">
      <strong class="important">How to play:</strong> Use your <strong>arrow keys</strong> to move the tiles. When two tiles with the same number touch, they <strong>merge into one!</strong>
    </p>
    <hr>
    <p>
    <strong class="important">Note:</strong> This site is the official version of 2048. You can play it on your phone via <a href="http://git.io/2048">http://git.io/2048.</a> All other apps or sites are derivatives or fakes, and should be used with caution.
    </p>
    <hr>
    <p>
    Created by <a href="http://gabrielecirulli.com" target="_blank">Gabriele Cirulli.</a> Based on <a href="https://itunes.apple.com/us/app/1024!/id823499224" target="_blank">1024 by Veewo Studio</a> and conceptually similar to <a href="http://asherv.com/threes/" target="_blank">Threes by Asher Vollmer.</a>
    </p>
  </div>

  <script src="js/bind_polyfill.js"></script>
  <script src="js/classlist_polyfill.js"></script>
  <script src="js/animframe_polyfill.js"></script>
  <script src="js/keyboard_input_manager.js"></script>
  <script src="js/html_actuator.js"></script>
  <script src="js/grid.js"></script>
  <script src="js/tile.js"></script>
  <script src="js/local_storage_manager.js"></script>
  <script src="js/game_manager.js"></script>
  <script src="js/application.js"></script>
</body>
</html>
```

Испытательный namespace: `k8s-homework-5`. Ниже — фактические команды и их выводы; ненулевой exit означает ошибку или ожидаемый отказ при эксперименте.

Манифест `templates/np-egress-calc.yaml`

```text
$ kubectl -n k8s-homework-5 apply -f -
networkpolicy.networking.k8s.io/calc-egress configured
```

```text
$ kubectl -n k8s-homework-5 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/calc?op=add&a=2&b=3', timeout=6).read().decode())
{"hostname":"calc-app-6b6b9df89c-r52r5","result":5.0}
```

```text
$ kubectl -n k8s-homework-5 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/audit-status', timeout=6).read().decode())
{"audit_url":"http://calc-audit:5000/record","detail":"HTTP 200","hostname":"calc-app-6b6b9df89c-r52r5","last_delivery_ok":true}
```

```text
$ kubectl -n k8s-homework-5 get svc calc-audit -o jsonpath={.spec.clusterIP}
10.111.55.77
```

```text
$ kubectl -n k8s-homework-games exec deploy/game-2048 -- wget -qO- -T 3 http://10.111.55.77:5000/count (exit 1)
wget: download timed out
command terminated with exit code 1
```

Испытательный namespace: `k8s-homework-5`. Ниже — фактические команды и их выводы; ненулевой exit означает ошибку или ожидаемый отказ при эксперименте.

Манифест `templates/deployment-v5.yaml`

```text
$ kubectl -n k8s-homework-5 apply -f -
Warning: would violate PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "calc-app" must set securityContext.allowPrivilegeEscalation=false), unrestricted capabilities (container "calc-app" must set securityContext.capabilities.drop=["ALL"]), runAsNonRoot != true (pod or container "calc-app" must set securityContext.runAsNonRoot=true), seccompProfile (pod or container "calc-app" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
deployment.apps/calc-app configured
```

```text
$ kubectl -n k8s-homework-5 get events --sort-by=.lastTimestamp
LAST SEEN   TYPE      REASON              OBJECT                             MESSAGE
5m14s       Normal    Pulled              pod/calc-app-d84cc6b96-j94sg       Container image "calc-app:v5" already present on machine
5m14s       Normal    Created             pod/calc-app-d84cc6b96-j94sg       Created container: calc-app
5m14s       Normal    Scheduled           pod/calc-app-d84cc6b96-l4q4j       Successfully assigned k8s-homework-5/calc-app-d84cc6b96-l4q4j to minikube
5m14s       Normal    SuccessfulCreate    replicaset/calc-app-d84cc6b96      Created pod: calc-app-d84cc6b96-l4q4j
5m14s       Normal    SuccessfulCreate    replicaset/calc-app-d84cc6b96      Created pod: calc-app-d84cc6b96-j94sg
5m14s       Normal    Scheduled           pod/tester                         Successfully assigned k8s-homework-5/tester to minikube
5m14s       Normal    ScalingReplicaSet   deployment/calc-audit              Scaled up replica set calc-audit-7c8678c76c from 0 to 1
5m14s       Normal    Scheduled           pod/calc-app-d84cc6b96-j94sg       Successfully assigned k8s-homework-5/calc-app-d84cc6b96-j94sg to minikube
5m14s       Normal    Scheduled           pod/calc-audit-7c8678c76c-xk5nv    Successfully assigned k8s-homework-5/calc-audit-7c8678c76c-xk5nv to minikube
5m14s       Normal    ScalingReplicaSet   deployment/calc-app                Scaled up replica set calc-app-d84cc6b96 from 0 to 2
5m14s       Normal    SuccessfulCreate    replicaset/calc-audit-7c8678c76c   Created pod: calc-audit-7c8678c76c-xk5nv
5m13s       Normal    Started             pod/calc-audit-7c8678c76c-xk5nv    Started container audit
5m13s       Normal    Created             pod/calc-audit-7c8678c76c-xk5nv    Created container: audit
5m13s       Normal    Pulling             pod/tester                         Pulling image "curlimages/curl:8.10.1"
5m13s       Normal    Pulled              pod/calc-audit-7c8678c76c-xk5nv    Container image "calc-audit:v1" already present on machine
5m13s       Normal    Started             pod/calc-app-d84cc6b96-j94sg       Started container calc-app
5m13s       Normal    Pulled              pod/calc-app-d84cc6b96-l4q4j       Container image "calc-app:v5" already present on machine
5m13s       Normal    Created             pod/calc-app-d84cc6b96-l4q4j       Created container: calc-app
5m13s       Normal    Started             pod/calc-app-d84cc6b96-l4q4j       Started container calc-app
5m7s        Normal    Started             pod/tester                         Started container curl
5m7s        Normal    Pulled              pod/tester                         Successfully pulled image "curlimages/curl:8.10.1" in 6.02s (6.02s including waiting). Image size: 9917437 bytes.
5m7s        Normal    Created             pod/tester                         Created container: curl
4m43s       Normal    Scheduled           pod/api-explorer                   Successfully assigned k8s-homework-5/api-explorer to minikube
4m42s       Normal    ScalingReplicaSet   deployment/calc-app                Scaled up replica set calc-app-6b6b9df89c from 0 to 1
4m42s       Normal    SuccessfulCreate    replicaset/calc-app-6b6b9df89c     Created pod: calc-app-6b6b9df89c-r52r5
4m42s       Normal    Pulled              pod/api-explorer                   Container image "curlimages/curl:8.10.1" already present on machine
4m42s       Normal    Created             pod/api-explorer                   Created container: curl
4m42s       Normal    Started             pod/api-explorer                   Started container curl
4m42s       Normal    Scheduled           pod/calc-app-6b6b9df89c-r52r5      Successfully assigned k8s-homework-5/calc-app-6b6b9df89c-r52r5 to minikube
4m42s       Normal    Pulled              pod/calc-app-6b6b9df89c-r52r5      Container image "calc-app:v5" already present on machine
4m42s       Normal    Created             pod/calc-app-6b6b9df89c-r52r5      Created container: calc-app
4m41s       Normal    SuccessfulCreate    replicaset/calc-app-6b6b9df89c     Created pod: calc-app-6b6b9df89c-cz9hk
4m41s       Normal    Started             pod/calc-app-6b6b9df89c-r52r5      Started container calc-app
4m41s       Normal    SuccessfulDelete    replicaset/calc-app-d84cc6b96      Deleted pod: calc-app-d84cc6b96-l4q4j
4m41s       Normal    Scheduled           pod/calc-app-6b6b9df89c-cz9hk      Successfully assigned k8s-homework-5/calc-app-6b6b9df89c-cz9hk to minikube
4m41s       Normal    Pulled              pod/calc-app-6b6b9df89c-cz9hk      Container image "calc-app:v5" already present on machine
4m41s       Normal    Killing             pod/calc-app-d84cc6b96-l4q4j       Stopping container calc-app
4m41s       Normal    Created             pod/calc-app-6b6b9df89c-cz9hk      Created container: calc-app
4m41s       Normal    ScalingReplicaSet   deployment/calc-app                Scaled down replica set calc-app-d84cc6b96 from 2 to 1
4m41s       Normal    ScalingReplicaSet   deployment/calc-app                Scaled up replica set calc-app-6b6b9df89c from 1 to 2
4m41s       Normal    Started             pod/calc-app-6b6b9df89c-cz9hk      Started container calc-app
4m40s       Normal    Killing             pod/calc-app-d84cc6b96-j94sg       Stopping container calc-app
4m40s       Normal    SuccessfulDelete    replicaset/calc-app-d84cc6b96      Deleted pod: calc-app-d84cc6b96-j94sg
4m40s       Normal    ScalingReplicaSet   deployment/calc-app                Scaled down replica set calc-app-d84cc6b96 from 1 to 0
5s          Warning   FailedCreate        replicaset/calc-app-d84cc6b96      Error creating: pods "calc-app-d84cc6b96-kfj7t" is forbidden: violates PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "calc-app" must set securityContext.allowPrivilegeEscalation=false), unrestricted capabilities (container "calc-app" must set securityContext.capabilities.drop=["ALL"]), runAsNonRoot != true (pod or container "calc-app" must set securityContext.runAsNonRoot=true), seccompProfile (pod or container "calc-app" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
5s          Warning   FailedCreate        replicaset/calc-app-d84cc6b96      Error creating: pods "calc-app-d84cc6b96-dhlgd" is forbidden: violates PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "calc-app" must set securityContext.allowPrivilegeEscalation=false), unrestricted capabilities (container "calc-app" must set securityContext.capabilities.drop=["ALL"]), runAsNonRoot != true (pod or container "calc-app" must set securityContext.runAsNonRoot=true), seccompProfile (pod or container "calc-app" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
5s          Warning   FailedCreate        replicaset/calc-app-d84cc6b96      Error creating: pods "calc-app-d84cc6b96-gfc2x" is forbidden: violates PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "calc-app" must set securityContext.allowPrivilegeEscalation=false), unrestricted capabilities (container "calc-app" must set securityContext.capabilities.drop=["ALL"]), runAsNonRoot != true (pod or container "calc-app" must set securityContext.runAsNonRoot=true), seccompProfile (pod or container "calc-app" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
5s          Warning   FailedCreate        replicaset/calc-app-d84cc6b96      Error creating: pods "calc-app-d84cc6b96-bhxt8" is forbidden: violates PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "calc-app" must set securityContext.allowPrivilegeEscalation=false), unrestricted capabilities (container "calc-app" must set securityContext.capabilities.drop=["ALL"]), runAsNonRoot != true (pod or container "calc-app" must set securityContext.runAsNonRoot=true), seccompProfile (pod or container "calc-app" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
5s          Normal    ScalingReplicaSet   deployment/calc-app                Scaled up replica set calc-app-d84cc6b96 from 0 to 1
5s          Warning   FailedCreate        replicaset/calc-app-d84cc6b96      Error creating: pods "calc-app-d84cc6b96-s2pm5" is forbidden: violates PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "calc-app" must set securityContext.allowPrivilegeEscalation=false), unrestricted capabilities (container "calc-app" must set securityContext.capabilities.drop=["ALL"]), runAsNonRoot != true (pod or container "calc-app" must set securityContext.runAsNonRoot=true), seccompProfile (pod or container "calc-app" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
5s          Warning   FailedCreate        replicaset/calc-app-d84cc6b96      Error creating: pods "calc-app-d84cc6b96-7lfls" is forbidden: violates PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "calc-app" must set securityContext.allowPrivilegeEscalation=false), unrestricted capabilities (container "calc-app" must set securityContext.capabilities.drop=["ALL"]), runAsNonRoot != true (pod or container "calc-app" must set securityContext.runAsNonRoot=true), seccompProfile (pod or container "calc-app" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
5s          Warning   FailedCreate        replicaset/calc-app-d84cc6b96      Error creating: pods "calc-app-d84cc6b96-fkp5m" is forbidden: violates PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "calc-app" must set securityContext.allowPrivilegeEscalation=false), unrestricted capabilities (container "calc-app" must set securityContext.capabilities.drop=["ALL"]), runAsNonRoot != true (pod or container "calc-app" must set securityContext.runAsNonRoot=true), seccompProfile (pod or container "calc-app" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
5s          Warning   FailedCreate        replicaset/calc-app-d84cc6b96      Error creating: pods "calc-app-d84cc6b96-frjz8" is forbidden: violates PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "calc-app" must set securityContext.allowPrivilegeEscalation=false), unrestricted capabilities (container "calc-app" must set securityContext.capabilities.drop=["ALL"]), runAsNonRoot != true (pod or container "calc-app" must set securityContext.runAsNonRoot=true), seccompProfile (pod or container "calc-app" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
4s          Warning   FailedCreate        replicaset/calc-app-d84cc6b96      Error creating: pods "calc-app-d84cc6b96-blkbx" is forbidden: violates PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "calc-app" must set securityContext.allowPrivilegeEscalation=false), unrestricted capabilities (container "calc-app" must set securityContext.capabilities.drop=["ALL"]), runAsNonRoot != true (pod or container "calc-app" must set securityContext.runAsNonRoot=true), seccompProfile (pod or container "calc-app" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
3s          Warning   FailedCreate        replicaset/calc-app-d84cc6b96      (combined from similar events): Error creating: pods "calc-app-d84cc6b96-5l75n" is forbidden: violates PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "calc-app" must set securityContext.allowPrivilegeEscalation=false), unrestricted capabilities (container "calc-app" must set securityContext.capabilities.drop=["ALL"]), runAsNonRoot != true (pod or container "calc-app" must set securityContext.runAsNonRoot=true), seccompProfile (pod or container "calc-app" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
```

Манифест `templates/deployment-secure.yaml`

```text
$ kubectl -n k8s-homework-5 apply -f -
deployment.apps/calc-app configured
```

```text
$ kubectl -n k8s-homework-5 rollout status deployment/calc-app --timeout=150s
deployment "calc-app" successfully rolled out
```

Испытательный namespace: `k8s-homework-5`. Ниже — фактические команды и их выводы; ненулевой exit означает ошибку или ожидаемый отказ при эксперименте.

```text
$ kubectl -n k8s-homework-5 exec tester -- curl -sS --max-time 3 http://calc-audit:5000/count (exit 28)
curl: (28) Connection timed out after 3003 milliseconds
command terminated with exit code 28
```

```text
$ kubectl -n k8s-homework-5 label pod tester app=calc --overwrite
pod/tester labeled
```

```text
$ kubectl -n k8s-homework-5 exec tester -- curl -sS --max-time 5 http://calc-audit:5000/count
{"count":5,"hostname":"calc-audit-7c8678c76c-xk5nv"}
```

```text
$ kubectl -n k8s-homework-5 label pod tester app=tester --overwrite
pod/tester labeled
```

```text
$ kubectl -n k8s-homework-5 auth can-i delete pods --as=system:serviceaccount:k8s-homework-5:reader (exit 1)
no
```

```text
$ kubectl -n k8s-homework-5 auth can-i list pods --as=system:serviceaccount:k8s-homework-5:reader
yes
```

```text
$ kubectl -n k8s-homework-5 exec tester -- nslookup calc-audit (exit 1)
Server:		10.96.0.10
Address:	10.96.0.10:53

Name:	calc-audit.k8s-homework-5.svc.cluster.local
Address: 10.111.55.77

** server can't find calc-audit.svc.cluster.local: NXDOMAIN

** server can't find calc-audit.cluster.local: NXDOMAIN


** server can't find calc-audit.svc.cluster.local: NXDOMAIN

** server can't find calc-audit.cluster.local: NXDOMAIN

command terminated with exit code 1
```

```text
$ kubectl -n k8s-homework-5 exec tester -- nslookup calc-audit.k8s-homework-5.svc.cluster.local
Server:		10.96.0.10
Address:	10.96.0.10:53

Name:	calc-audit.k8s-homework-5.svc.cluster.local
Address: 10.111.55.77
```

## Игра в защищённом namespace

![2048](game-secure.jpg)
