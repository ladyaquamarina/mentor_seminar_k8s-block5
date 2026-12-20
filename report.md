# Отчёт. Сеть и безопасность

## Задание 01. Плоская сеть

Без NetworkPolicy достаточно знать DNS сервиса и порт. CoreDNS создаёт записи Service и kubelet настраивает DNS search. Посторонний Pod может прочитать историю audit, его ограждает ingress-политика. В сохранённой проверке использован endpoint `/count` вместо `/last`.

**Файлы для проверки:** [`templates/deployment-v5.yaml`](templates/deployment-v5.yaml), [`templates/service.yaml`](templates/service.yaml), [`templates/audit-deployment.yaml`](templates/audit-deployment.yaml), [`templates/audit-service.yaml`](templates/audit-service.yaml), [`templates/tester-pod.yaml`](templates/tester-pod.yaml).

```text
$ kubectl -n k8s-homework-5 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/calc?op=mul&a=6&b=7', timeout=6).read().decode())
{"hostname":"calc-app-d84cc6b96-j94sg","result":42.0}
```

```text
$ kubectl -n k8s-homework-5 exec tester -- curl -sS --max-time 5 http://calc-audit:5000/count
{"count":1,"hostname":"calc-audit-7c8678c76c-xk5nv"}
```

## Задание 02. Карта трафика

Клиент → calc-service:80 → calc:5000 → calc-audit:5000; audit принимает запись и не инициирует соединений. В `app/app.py` отправка audit обёрнута в обработку исключений, вычисление продолжается; для строгого аудита необходима надёжная доставка/буферизация с контролем ошибок. Калькулятор доступен пользователю через внешний вход, audit внутренний ClusterIP.

**Файлы для проверки:** [`templates/deployment-v5.yaml`](templates/deployment-v5.yaml), [`templates/service.yaml`](templates/service.yaml), [`templates/audit-service.yaml`](templates/audit-service.yaml), [`app/app.py`](app/app.py).

```text
$ kubectl -n k8s-homework-5 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/audit-status', timeout=6).read().decode())
{"audit_url":"http://calc-audit:5000/record","detail":"HTTP 200","hostname":"calc-app-d84cc6b96-j94sg","last_delivery_ok":true}
```

## Задание 03. Default-deny

Default-deny ingress блокирует вход к защищаемым подам. Port-forward может продолжить работу, поскольку kubelet соединяется с подом со стороны узла. Проверка политики — реальный запрос из обычного Pod до и после. Сохранён результат проверки доступа tester к audit после применения политики.

**Файлы для проверки:** [`templates/np-default-deny.yaml`](templates/np-default-deny.yaml), [`templates/tester-pod.yaml`](templates/tester-pod.yaml).

```text
$ kubectl -n k8s-homework-5 apply -f -
networkpolicy.networking.k8s.io/default-deny-ingress created
```

```text
$ kubectl -n k8s-homework-5 exec tester -- curl -sS --max-time 5 http://calc-audit:5000/count (exit 28)
curl: (28) Connection timed out after 5001 milliseconds
command terminated with exit code 28
```

## Задание 04. Разрешающие политики

`spec.podSelector` выбирает защищаемые Pod, `ingress.from` источники; ошибка в метке источника блокирует законный трафик. Calc публичен, поэтому from не нужен; audit разрешён только calc в том же namespace. Метки меняет субъект с RBAC permissions create/patch/update pods; нужны ограничение прав и admission-политики. После установки allow-политик запрос calculator к audit успешен; tester по-прежнему не имеет доступа.

**Файлы для проверки:** [`templates/np-allow-calc.yaml`](templates/np-allow-calc.yaml), [`templates/np-allow-audit.yaml`](templates/np-allow-audit.yaml).

```text
$ kubectl -n k8s-homework-5 apply -f -
networkpolicy.networking.k8s.io/allow-calc-ingress created
```

```text
$ kubectl -n k8s-homework-5 apply -f -
networkpolicy.networking.k8s.io/allow-audit-from-calc created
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

## Задание 05. Игра в отдельном namespace

PodSelector в from без namespaceSelector выбирает только Pod namespace политики. Публичной игре достаточно входящих соединений, egress можно запретить. Отдельный namespace также задаёт область политик, прав и ресурсов. Снимок и проверки сделаны на игре после усиления безопасности в задании 13.

**Файлы для проверки:** [`templates/game-namespace.yaml`](templates/game-namespace.yaml), [`templates/game-deployment.yaml`](templates/game-deployment.yaml), [`templates/game-service.yaml`](templates/game-service.yaml).

```text
$ kubectl -n k8s-homework-games exec deploy/game-2048 -- wget -qO- -T 3 http://calc-audit.k8s-homework-5:5000/count (exit 1)
wget: bad address 'calc-audit.k8s-homework-5:5000'
command terminated with exit code 1
```

```text
$ kubectl -n k8s-homework-games exec deploy/game-2048 -- wget -qO- -T 3 http://10.111.55.77:5000/count (exit 1)
wget: download timed out
command terminated with exit code 1
```

**Скриншот:** [`game-secure.jpg`](game-secure.jpg) — Игра 2048 после развёртывания в защищённом namespace.

![Игра 2048 после развёртывания в защищённом namespace](game-secure.jpg)

## Задание 06. Egress

Для калькулятора DNS нужен до соединения с audit по имени; разрешены TCP и UDP 53 к kube-system и TCP 5000 к audit. Ограничение egress сокращает каналы утечки. Tester не выбран политикой egress и сохраняет исходящий доступ. Сохранены успешная доставка записи в audit и ошибка исходящего HTTP-запроса.

**Файлы для проверки:** [`templates/np-egress-calc.yaml`](templates/np-egress-calc.yaml).

```text
$ kubectl -n k8s-homework-5 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/audit-status', timeout=6).read().decode())
{"audit_url":"http://calc-audit:5000/record","detail":"HTTP 200","hostname":"calc-app-d84cc6b96-j94sg","last_delivery_ok":true}
```

```text
$ kubectl -n k8s-homework-5 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://example.com:80/', timeout=6).read().decode()) (exit 1)
TimeoutError: timed out
    raise URLError(err)
urllib.error.URLError: <urlopen error timed out>
command terminated with exit code 1
```

## Задание 07. ServiceAccount

Даже токен без прикладных прав даёт злоумышленнику идентичность в API. Его подпись и claims проверяет API-сервер. `automountServiceAccountToken: false` отключает ненужный токен. Проверка запрета доступа к secrets приведена в задании 08.

**Файлы для проверки:** [`templates/sa.yaml`](templates/sa.yaml), [`templates/api-explorer.yaml`](templates/api-explorer.yaml).

## Задание 08. Role и RoleBinding

ServiceAccount — субъект, Role — разрешения get/list pods в demo, RoleBinding — связь; удаление любого компонента лишает доступа или идентичности. ClusterRole имеет кластерный scope и может применяться также через RoleBinding. RBAC хранится в API кластера, проверяется `kubectl auth can-i --as=system:serviceaccount:demo:reader`. Проверка разрешений выполнена командой `auth can-i`.

**Файлы для проверки:** [`templates/sa.yaml`](templates/sa.yaml), [`templates/role.yaml`](templates/role.yaml), [`templates/rolebinding.yaml`](templates/rolebinding.yaml), [`templates/api-explorer.yaml`](templates/api-explorer.yaml).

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

## Задание 09. Токен ServiceAccount

Принцип минимальных привилегий — только необходимые права. Если потребуется читать ConfigMap, нужна отдельная SA и Role с get на конкретный ресурс плюс RoleBinding и токен. Отсутствие токена уменьшает поверхность атаки, в том числе при последующем расширении прав.

**Файлы для проверки:** [`templates/deployment-secure.yaml`](templates/deployment-secure.yaml).

```text
$ kubectl -n k8s-homework-5 exec deploy/calc-app -- ls /var/run/secrets/kubernetes.io/serviceaccount (exit 2)
ls: cannot access '/var/run/secrets/kubernetes.io/serviceaccount': No such file or directory
command terminated with exit code 2
```

## Задание 10. Security context

Read-only ФС не даёт писать в слой контейнера, emptyDir предоставляет записываемый /data; для долговечных данных нужен PVC. fsGroup помогает дать доступ к тому процессу с uid/gid 1000. Non-root, запрет escalation, drop ALL и seccomp снижают возможности вредоносного кода и риск выхода из контейнера; read-only ФС сдерживает модификацию файлов. Запрет записи проверен на `/root/test`.

**Файлы для проверки:** [`templates/deployment-secure.yaml`](templates/deployment-secure.yaml).

```text
$ kubectl -n k8s-homework-5 exec deploy/calc-app -- id
uid=1000 gid=1000 groups=1000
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

## Задание 11. Pod Security Standards

API admission проверяет PSS при создании Pod. Enforce отклоняет, warn выдаёт предупреждение, audit записывает нарушение. Сначала warn/audit позволяют оценить совместимость. Deployment может быть принят, а ReplicaSet не сможет создать новые поды — rollout застрянет.

**Файлы для проверки:** [`templates/deployment-secure.yaml`](templates/deployment-secure.yaml).

```text
$ kubectl -n k8s-homework-5 apply -f -
Warning: would violate PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "calc-app" must set securityContext.allowPrivilegeEscalation=false), unrestricted capabilities (container "calc-app" must set securityContext.capabilities.drop=["ALL"]), runAsNonRoot != true (pod or container "calc-app" must set securityContext.runAsNonRoot=true), seccompProfile (pod or container "calc-app" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
deployment.apps/calc-app configured
```

```text
$ kubectl -n k8s-homework-5 get events --sort-by=.lastTimestamp
5s          Warning   FailedCreate        replicaset/calc-app-d84cc6b96      Error creating: pods "calc-app-d84cc6b96-kfj7t" is forbidden: violates PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "calc-app" must set securityContext.allowPrivilegeEscalation=false), unrestricted capabilities (container "calc-app" must set securityContext.capabilities.drop=["ALL"]), runAsNonRoot != true (pod or container "calc-app" must set securityContext.runAsNonRoot=true), seccompProfile (pod or container "calc-app" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
5s          Warning   FailedCreate        replicaset/calc-app-d84cc6b96      Error creating: pods "calc-app-d84cc6b96-dhlgd" is forbidden: violates PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "calc-app" must set securityContext.allowPrivilegeEscalation=false), unrestricted capabilities (container "calc-app" must set securityContext.capabilities.drop=["ALL"]), runAsNonRoot != true (pod or container "calc-app" must set securityContext.runAsNonRoot=true), seccompProfile (pod or container "calc-app" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
5s          Warning   FailedCreate        replicaset/calc-app-d84cc6b96      Error creating: pods "calc-app-d84cc6b96-gfc2x" is forbidden: violates PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "calc-app" must set securityContext.allowPrivilegeEscalation=false), unrestricted capabilities (container "calc-app" must set securityContext.capabilities.drop=["ALL"]), runAsNonRoot != true (pod or container "calc-app" must set securityContext.runAsNonRoot=true), seccompProfile (pod or container "calc-app" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
5s          Warning   FailedCreate        replicaset/calc-app-d84cc6b96      Error creating: pods "calc-app-d84cc6b96-bhxt8" is forbidden: violates PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "calc-app" must set securityContext.allowPrivilegeEscalation=false), unrestricted capabilities (container "calc-app" must set securityContext.capabilities.drop=["ALL"]), runAsNonRoot != true (pod or container "calc-app" must set securityContext.runAsNonRoot=true), seccompProfile (pod or container "calc-app" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
5s          Warning   FailedCreate        replicaset/calc-app-d84cc6b96      Error creating: pods "calc-app-d84cc6b96-s2pm5" is forbidden: violates PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "calc-app" must set securityContext.allowPrivilegeEscalation=false), unrestricted capabilities (container "calc-app" must set securityContext.capabilities.drop=["ALL"]), runAsNonRoot != true (pod or container "calc-app" must set securityContext.runAsNonRoot=true), seccompProfile (pod or container "calc-app" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
5s          Warning   FailedCreate        replicaset/calc-app-d84cc6b96      Error creating: pods "calc-app-d84cc6b96-7lfls" is forbidden: violates PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "calc-app" must set securityContext.allowPrivilegeEscalation=false), unrestricted capabilities (container "calc-app" must set securityContext.capabilities.drop=["ALL"]), runAsNonRoot != true (pod or container "calc-app" must set securityContext.runAsNonRoot=true), seccompProfile (pod or container "calc-app" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
5s          Warning   FailedCreate        replicaset/calc-app-d84cc6b96      Error creating: pods "calc-app-d84cc6b96-fkp5m" is forbidden: violates PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "calc-app" must set securityContext.allowPrivilegeEscalation=false), unrestricted capabilities (container "calc-app" must set securityContext.capabilities.drop=["ALL"]), runAsNonRoot != true (pod or container "calc-app" must set securityContext.runAsNonRoot=true), seccompProfile (pod or container "calc-app" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
5s          Warning   FailedCreate        replicaset/calc-app-d84cc6b96      Error creating: pods "calc-app-d84cc6b96-frjz8" is forbidden: violates PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "calc-app" must set securityContext.allowPrivilegeEscalation=false), unrestricted capabilities (container "calc-app" must set securityContext.capabilities.drop=["ALL"]), runAsNonRoot != true (pod or container "calc-app" must set securityContext.runAsNonRoot=true), seccompProfile (pod or container "calc-app" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
4s          Warning   FailedCreate        replicaset/calc-app-d84cc6b96      Error creating: pods "calc-app-d84cc6b96-blkbx" is forbidden: violates PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "calc-app" must set securityContext.allowPrivilegeEscalation=false), unrestricted capabilities (container "calc-app" must set securityContext.capabilities.drop=["ALL"]), runAsNonRoot != true (pod or container "calc-app" must set securityContext.runAsNonRoot=true), seccompProfile (pod or container "calc-app" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
3s          Warning   FailedCreate        replicaset/calc-app-d84cc6b96      (combined from similar events): Error creating: pods "calc-app-d84cc6b96-5l75n" is forbidden: violates PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "calc-app" must set securityContext.allowPrivilegeEscalation=false), unrestricted capabilities (container "calc-app" must set securityContext.capabilities.drop=["ALL"]), runAsNonRoot != true (pod or container "calc-app" must set securityContext.runAsNonRoot=true), seccompProfile (pod or container "calc-app" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
```

## Задание 12. Инцидент

| Симптом | Причина | Исправление |
|---|---|---|
| Нет подов калькулятора | неполный securityContext и нет корректного тома | non-root, RuntimeDefault, drop ALL, no escalation, emptyDir |
| Audit не получает записи | policy разрешает app: calc-app вместо calc | app: calc |
| reader получает Forbidden | RoleBinding указывает kube-system | namespace: demo |

Порядок — admission/состояние подов, связность сети, права API. Недоступность подов может вызвать простой, ошибочные права могут также дать незапланированный доступ.

**Файлы для проверки:** [`templates/broken/01-np-audit.yaml`](templates/broken/01-np-audit.yaml), [`templates/broken/02-rolebinding.yaml`](templates/broken/02-rolebinding.yaml), [`templates/broken/03-deployment-secure.yaml`](templates/broken/03-deployment-secure.yaml).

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
$ kubectl -n k8s-homework-5 auth can-i list pods --as=system:serviceaccount:k8s-homework-5:reader
yes
```

## Задание 13. Безопасная игровая зона

В templates/final настроены restricted namespace, NodePort (80 → 8080), default-deny ingress и egress, только вход на 8080, отключение токена и непривилегированный nginx. Порт контейнера 8080 выбран для запуска без root и capabilities.

**Файлы для проверки:** [`templates/final/namespace.yaml`](templates/final/namespace.yaml), [`templates/final/deployment.yaml`](templates/final/deployment.yaml), [`templates/final/service.yaml`](templates/final/service.yaml), [`templates/final/networkpolicies.yaml`](templates/final/networkpolicies.yaml).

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
$ kubectl -n k8s-homework-games exec deploy/game-2048 -- wget -qO- http://127.0.0.1:8080/
<!DOCTYPE html>
  <title>2048</title>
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
$ kubectl -n k8s-homework-games exec deploy/game-2048 -- wget -qO- -T 3 http://10.111.55.77:5000/count (exit 1)
wget: download timed out
command terminated with exit code 1
```

**Скриншот:** [`game-secure.jpg`](game-secure.jpg) — Работа игры после настройки restricted namespace и NetworkPolicy.

![Работа игры после настройки restricted namespace и NetworkPolicy](game-secure.jpg)

## Разминка 1. DNS

Короткое имя audit резолвится в своём namespace, FQDN работает из любого namespace при доступной сети; DNS сам по себе не даёт доступа.

**Файлы для проверки:** [`templates/tester-pod.yaml`](templates/tester-pod.yaml), [`templates/audit-service.yaml`](templates/audit-service.yaml).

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

## Разминка 2. Смена метки

NetworkPolicy пересчитывается по меткам, Pod пересоздавать не нужно; изменение меток требует разрешений patch/update pods.

**Файлы для проверки:** [`templates/np-allow-audit.yaml`](templates/np-allow-audit.yaml), [`templates/tester-pod.yaml`](templates/tester-pod.yaml).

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

## Разминка 3. Проверка разрешений

`can-i --list` показывает права reader, get/list pods разрешены в demo, чтение secrets, удаление pod и доступ к чужим namespace не выданы. Проверять can-i полезно при разработке Role/RoleBinding и диагностике Forbidden.

**Файлы для проверки:** [`templates/role.yaml`](templates/role.yaml), [`templates/rolebinding.yaml`](templates/rolebinding.yaml).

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

```text
$ kubectl -n k8s-homework-5 auth can-i delete pods --as=system:serviceaccount:k8s-homework-5:reader (exit 1)
no
```

```text
$ kubectl -n k8s-homework-5 auth can-i list pods --as=system:serviceaccount:k8s-homework-5:reader
yes
```

## Разминка 4. Warn и enforce

Warn позволяет создавать несовместимые Pod с предупреждениями, enforce отклоняет их. После устранения нарушений можно включить enforce.

**Файлы для проверки:** [`templates/deployment-secure.yaml`](templates/deployment-secure.yaml).

```text
$ kubectl -n k8s-homework-5 apply -f -
Warning: would violate PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "calc-app" must set securityContext.allowPrivilegeEscalation=false), unrestricted capabilities (container "calc-app" must set securityContext.capabilities.drop=["ALL"]), runAsNonRoot != true (pod or container "calc-app" must set securityContext.runAsNonRoot=true), seccompProfile (pod or container "calc-app" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
deployment.apps/calc-app configured
```
