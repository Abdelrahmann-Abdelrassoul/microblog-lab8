// Registers the Jira Cloud site for the "Jenkins for Jira" app (plugin has no JCasC support).
import com.atlassian.jira.cloud.jenkins.config.JiraCloudPluginConfig
import com.atlassian.jira.cloud.jenkins.config.JiraCloudSiteConfig

def site = System.getenv('JIRA_SITE')
def webhookUrl = System.getenv('JIRA_WEBHOOK_URL')
if (site && webhookUrl) {
    def cfg = JiraCloudPluginConfig.get()
    cfg.setSites([new JiraCloudSiteConfig(site, webhookUrl, 'jira-secret')])
    cfg.save()
    println "Jira Cloud site configured: ${site}"
}
