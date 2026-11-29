// Lab 8 - CI/CD with Jenkins (Flask microblog)
// GitHub -> Jenkins -> Lint/Bandit -> Pytest+Coverage -> SonarQube -> Quality Gate -> Package
// Notifications: Slack (post block). Traceability: Jira (issue keys in commit messages, e.g. "MAINT-204: ...").
pipeline {
    agent any

    options {
        timestamps()
        buildDiscarder(logRotator(numToKeepStr: '20'))
        disableConcurrentBuilds()
    }

    triggers {
        githubPush()             // webhook-driven build on every push
        cron('H 2 * * *')        // nightly build (~02:00)
    }

    environment {
        PYTHON           = 'python3.11'
        VENV             = "${WORKSPACE}/venv"
        SONARQUBE_SERVER = 'MySonar'
        SLACK_CHANNEL    = '#jenkins-notify'
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
                sh 'git log -1 --pretty=format:"%h %an: %s"'
            }
        }

        stage('Install Dependencies') {
            steps {
                sh '''
                    "$PYTHON" -m venv "$VENV"
                    . "$VENV/bin/activate"
                    pip install --upgrade pip
                    pip install -r requirements.txt -r requirements-dev.txt
                '''
            }
        }

        stage('Lint & Static Analysis') {
            steps {
                sh '''
                    . "$VENV/bin/activate"
                    pylint app --exit-zero --output-format=parseable > pylint-report.txt
                    tail -n 3 pylint-report.txt
                    bandit -r app -f json -o bandit-report.json --exit-zero
                    bandit -r app -f txt --exit-zero | tail -n 20
                '''
            }
            post {
                always { archiveArtifacts artifacts: 'pylint-report.txt, bandit-report.json', allowEmptyArchive: true }
            }
        }

        stage('Unit Tests (coverage)') {
            steps {
                sh '''
                    . "$VENV/bin/activate"
                    pytest tests \
                        --cov=app --cov-report=xml:coverage.xml --cov-report=term \
                        --junitxml=test-results.xml
                '''
            }
            post {
                always {
                    junit 'test-results.xml'
                    archiveArtifacts artifacts: 'coverage.xml', allowEmptyArchive: true
                }
            }
        }

        stage('SonarQube Analysis') {
            steps {
                withSonarQubeEnv("${SONARQUBE_SERVER}") {
                    sh 'sonar-scanner -Dsonar.projectVersion=${BUILD_NUMBER}'
                }
            }
        }

        stage('Quality Gate') {
            steps {
                timeout(time: 5, unit: 'MINUTES') {
                    // Gate: coverage >= 80%, maintainability >= B, code smells <= 100
                    waitForQualityGate abortPipeline: true
                }
            }
        }

        stage('Package Application') {
            steps {
                sh '''
                    tar czf microblog-${BUILD_NUMBER}.tar.gz \
                        app migrations microblog.py config.py boot.sh requirements.txt Dockerfile
                    if command -v docker >/dev/null 2>&1; then
                        docker build -t microblog-app:${BUILD_NUMBER} .
                    else
                        echo "Docker not available on this agent - archived source package only"
                    fi
                '''
                archiveArtifacts artifacts: "microblog-${BUILD_NUMBER}.tar.gz", fingerprint: true
            }
        }
    }

    post {
        success {
            slackSend channel: env.SLACK_CHANNEL, color: 'good',
                message: "SUCCESS: ${env.JOB_NAME} #${env.BUILD_NUMBER} - quality gate passed (<${env.BUILD_URL}|open build>)"
        }
        failure {
            slackSend channel: env.SLACK_CHANNEL, color: 'danger',
                message: "FAILED: ${env.JOB_NAME} #${env.BUILD_NUMBER} (<${env.BUILD_URL}|open build>)"
        }
        always {
            // Sends build status to every Jira issue key found in the commit messages (e.g. MAINT-204)
            catchError(buildResult: null, stageResult: null) {
                jiraSendBuildInfo()
            }
        }
    }
}
